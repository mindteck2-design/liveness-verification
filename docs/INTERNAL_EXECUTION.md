# Internal Execution Deep Dive

This document goes one level deeper than [`ARCHITECTURE.md`](ARCHITECTURE.md).

The important idea:

| Function | Role |
|---|---|
| `SessionService.process_frame()` | **Coordinator** — loads session, runs analysis, applies decisions, audits, returns JSON |
| `FramePipeline.analyze()` | **Computer vision engine** — face, quality, spoof, landmarks, gesture metrics |
| `ChallengeOrchestrator.apply_frame()` | **Decision engine** — state machine: pass / continue / fail / advance |

These three work together to decide whether a real person performed the requested facial action.

Source files:

- [`backend/app/domain/session_service.py`](../backend/app/domain/session_service.py)
- [`backend/app/inference/pipeline.py`](../backend/app/inference/pipeline.py)
- [`backend/app/domain/challenge_orchestrator.py`](../backend/app/domain/challenge_orchestrator.py)
- [`backend/app/domain/liveness_policy.py`](../backend/app/domain/liveness_policy.py)
- [`backend/app/inference/geometry/pitch_yaw.py`](../backend/app/inference/geometry/pitch_yaw.py)
- [`backend/app/inference/geometry/ear.py`](../backend/app/inference/geometry/ear.py)
- [`backend/app/inference/geometry/mouth.py`](../backend/app/inference/geometry/mouth.py)

---

## 1. Internal execution architecture

```mermaid
flowchart TD
  Frame[Camera frame BGR]
  PF[SessionService.process_frame]
  Load[Load session + challenge + motion_state]
  Analyze[FramePipeline.analyze]
  Face[Face detection YOLO]
  Qual[Image quality]
  Spoof[Spoof detection]
  Geom[Facial geometry + gesture]
  Analysis[FrameAnalysis object]
  Orch[ChallengeOrchestrator.apply_frame]
  Dec{Gesture passed and policy OK?}
  Pass[Mark challenge passed / advance]
  Cont[Continue or fail / timeout]
  Save[Update session + audit DB]
  JSON[JSON response to React]

  Frame --> PF --> Load --> Analyze
  Analyze --> Face --> Qual --> Spoof --> Geom --> Analysis
  Analysis --> Orch --> Dec
  Dec -->|Yes| Pass --> Save
  Dec -->|No| Cont --> Save
  Save --> JSON
```

### Real example: challenge is `turnLeft`

The backend must answer four questions:

1. Is a face visible?
2. Is the image good enough to analyze?
3. Does the face appear live rather than spoofed?
4. Did the person actually turn their head left?

Those are separate computations. Only the orchestrator combines them into a session decision.

---

## 2. `FramePipeline.analyze()` — computer vision engine

Called as:

```python
analysis = self.pipeline.analyze(
    frame_bgr,
    challenge=challenge,      # e.g. "turnLeft"
    motion_state=motion,      # previous temporal state from DB
)
```

| Input | Purpose |
|---|---|
| `frame_bgr` | Current camera image (OpenCV BGR `ndarray`) |
| `challenge` | Active action id (`blink`, `turnLeft`, `smile`, …) |
| `motion_state` | Persistent gesture state across frames |

```mermaid
flowchart LR
  In[BGR frame] --> Y[YOLO face box]
  Y --> Q[QualityAssessor]
  Q --> S[HeuristicAntiSpoof]
  S --> L[MediaPipe landmarks]
  L --> G[Gesture updater]
  G --> Out[FrameAnalysis]
```

Exact order in code: detect → quality → spoof → landmarks → gesture flags → return `FrameAnalysis`.

---

## 3. Face detection

Implementation: [`YoloFaceDetector`](../backend/app/inference/detectors/yolo_face.py)

Returns boxes like:

```text
FaceBox(x1=100, y1=80, x2=300, y2=350, confidence=0.98)
```

`process_frame` / UI consume:

| Field | Meaning |
|---|---|
| `analysis.face_count` | How many faces |
| `analysis.primary_face` | Selected box |
| `analysis.centered` | Nose near oval center (from landmarks) |

Face detection finds a face. It does **not** prove liveness by itself.

Config: `yolo_weights`, `yolo_conf`, `single_face_only` in [`backend/configs/default.yaml`](../backend/configs/default.yaml).

---

## 4. Image quality

Implementation: [`QualityAssessor`](../backend/app/inference/detectors/quality.py)

Exposed fields:

```text
analysis.quality.ok
analysis.quality.level      # ok | dark | bright | blurry | small_face
analysis.quality.message
analysis.quality.luminance
analysis.quality.blur_var
```

### A. Luminance (brightness)

Average intensity over the face ROI (or full frame if no face):

\[
L = \frac{1}{N}\sum_{i=1}^{N} I_i
\]

Defaults: reject if \(L < 45\) (dark) or \(L > 210\) (bright).

### B. Blur variance (sharpness)

```python
laplacian = cv2.Laplacian(roi_gray, cv2.CV_64F)
blur_var = laplacian.var()
```

Higher variance → more edges → sharper. Default reject if `blur_var < 40`.

Also checks **face area ratio** vs frame (default min `0.04`).

---

## 5. Spoof detection

Implementation: [`HeuristicAntiSpoof`](../backend/app/inference/detectors/antispoof.py)

**Score direction (this codebase):** `spoof.score` is **higher = more likely live**.

```text
SpoofResult(
  score=0.72,      # live likelihood 0..1-ish
  is_live=True,    # score >= threshold (default 0.55)
  method="heuristic",
  detail="lap=... chroma=... entropy=..."
)
```

```mermaid
flowchart LR
  Crop[Face crop] --> Tex[Texture Laplacian]
  Crop --> Col[Color std]
  Crop --> Ent[Gray entropy]
  Tex --> Blend[Weighted live score]
  Col --> Blend
  Ent --> Blend
  Blend --> Thr{score >= threshold?}
  Thr -->|Yes| Live[is_live True]
  Thr -->|No| Fake[is_live False]
```

This is a **baseline heuristic**, not a trained CNN. The `AntiSpoofDetector` protocol allows swapping in ONNX/YOLO-cls later without changing domain code.

Policy uses:

- During challenges: `spoof.score >= spoof_threshold * 0.7` ([`LivenessPolicy.allow_challenge_progress`](../backend/app/domain/liveness_policy.py))
- Final verify: `spoof.score >= spoof_threshold` (`final_pass`)

---

## 6. Facial geometry and motion

Landmarks: MediaPipe **Tasks** `FaceLandmarker` ([`landmarks_mediapipe.py`](../backend/app/inference/detectors/landmarks_mediapipe.py)).

Geometry helpers:

| Signal | Module | Used for |
|---|---|---|
| EAR | `geometry/ear.py` | blink, blinkTwice |
| Pitch proxy | `geometry/pitch_yaw.py` | nod, lookUp |
| Yaw proxy | `geometry/pitch_yaw.py` | turnLeft, turnRight |
| MAR / smile score | `geometry/mouth.py` | mouthOpen, smile |

### Head orientation (proxies, not full 3D PnP)

This project uses **landmark proxies**, not absolute Euler degrees from a full pose solver:

- **Yaw proxy** ≈ `nose.x - eyeMid.x` → left/right turn  
- **Pitch proxy** ≈ `nose.y - eyeMid.y` → nod / look up  

Signs are relative to an adaptive **baseline** stored in `motion_state`.

### Why motion state is persisted

```python
motion = json.loads(row.motion_state or "{}") or reset_motion_state()
analysis = self.pipeline.analyze(..., motion_state=motion)
row.motion_state = json.dumps(analysis.meta["motion_state"], ...)
```

```mermaid
flowchart LR
  Prev[motion_state from DB] --> Pipe[FramePipeline]
  Frame[Current frame] --> Pipe
  Pipe --> Pose[Current EAR pitch yaw MAR]
  Pose --> Cmp[Compare to baseline / phase]
  Cmp --> Next[Updated motion_state]
  Next --> DB[Save to session row]
  DB --> NextFrame[Next camera frame]
```

Without temporal state, the system cannot tell “already looking left” from “just performed turn left”.

### Example: `turnLeft` over frames

| Frame | Yaw proxy vs baseline | Phase |
|---|---|---|
| 1 | ~0 | idle — learning baseline |
| 2 | decreasing | still idle |
| 3 | past `turn_delta` | phase=`turned` |
| 4 | still turned | hold |
| 5 | back near baseline | **gesture_passed=True** |

Same pattern for nod (pitch down→return), lookUp (pitch up→return), mouthOpen (MAR up→return), smile (score above baseline for N frames).

---

## 7. `ChallengeOrchestrator.apply_frame()` — decision engine

```python
outcome = self.orchestrator.apply_frame(row, analysis)
```

### Inputs

**Session row**

- `status`, `active_index`, `challenge_order`, `passed_challenges`
- `deadline_ms`, `seconds_left`, `instruction`

**Analysis**

- `face_count`, `centered`, `quality`, `spoof`, `gesture_passed`, `meta`

### Example session

```text
status = challenge_active
challenge_order = ["blink", "turnLeft", "smile", ...]
active_index = 1   → challenge = "turnLeft"
```

Pipeline already set `analysis.gesture_passed` if the turn motion completed.

Orchestrator then (simplified from real code):

```mermaid
flowchart TD
  Start[apply_frame] --> Status{row.status}
  Status -->|aligning| Align[Require face + quality + centered]
  Align -->|stable for align_stable_ms| StartCh[begin_challenge 0]
  Status -->|challenge_active| Timer{past deadline?}
  Timer -->|Yes| Fail[challenge_failed timeout]
  Timer -->|No face| WaitFace[instruction: no face]
  Timer -->|policy block| WaitQ[show quality message]
  Timer -->|policy OK| Gest{gesture_passed?}
  Gest -->|No| Keep[keep waiting]
  Gest -->|Yes| Mark[add to passed_challenges]
  Mark --> More{more challenges?}
  More -->|Yes| Next[begin_challenge next index]
  More -->|No| Final{final_pass spoof OK?}
  Final -->|Yes| Verified[status=verified]
  Final -->|No| SpoofFail[challenge_failed spoof]
```

### Challenge IDs in this repo

Use camelCase ids: `turnLeft`, `turnRight`, `blinkTwice`, `lookUp`, `mouthOpen` — not `turn_left`.

### Separation of concerns

| Layer | Question it answers |
|---|---|
| Face + quality + spoof | Is this frame usable and does it look live? |
| Geometry + motion | What movement happened? (`gesture_passed`) |
| ChallengeOrchestrator | Does that satisfy the **requested** challenge and session rules? |

Example: clear face, live spoof score, but head turned **right** while challenge is `turnLeft` → `gesture_passed` stays false → challenge does not pass.

That is the boundary between **CV inference** and **business / state-machine logic**.

---

## 8. End-to-end: one frame with `turnLeft`

```mermaid
sequenceDiagram
  participant UI as React
  participant S as process_frame
  participant P as analyze
  participant O as apply_frame
  participant DB as SQLite

  UI->>S: frame + session_id
  S->>DB: load row, motion_state
  S->>P: analyze(frame, turnLeft, motion)
  P-->>S: face=1 quality.ok spoof.score gesture_passed?
  S->>O: apply_frame(row, analysis)
  alt gesture_passed
    O-->>S: challenge_passed / next or verified
  else still moving / blocked
    O-->>S: same challenge + updated instruction
  end
  S->>DB: save motion + audit events
  S-->>UI: SessionResponse JSON
```

Illustrative numbers when the turn completes:

1. Face detection — PASS — count 1, centered  
2. Quality — PASS — luminance ~120, blur_var ~150  
3. Spoof — PASS — score 0.72 ≥ soft threshold  
4. Geometry — ACTION — yaw crossed delta then returned  
5. Orchestrator — CHALLENGE PASSED — advance index  
6. UI — next instruction + timer reset  

---

## 9. `LivenessPolicy` gates (actual code)

```python
allow_align_progress:
  face_count == 1 AND quality.ok AND centered AND landmarks

allow_challenge_progress:
  face_count == 1 AND quality.ok AND landmarks
  AND spoof.score >= spoof_threshold * 0.7

final_pass:
  all_challenges_passed AND spoof.score >= spoof_threshold
```

So a frame can look “mostly fine” and still not advance if centering, quality, landmarks, or spoof soft-gate fails.

---

## 10. Coordinator checklist (`process_frame`)

Exact responsibilities in [`session_service.py`](../backend/app/domain/session_service.py):

1. Load session or 404  
2. Rate-limit frames (`frame_min_interval_ms`)  
3. Resize if larger than `max_dimension`  
4. Resolve active `challenge` from `challenge_order[active_index]`  
5. Load `motion_state` JSON  
6. Call `pipeline.analyze`  
7. Persist updated `motion_state`  
8. Call `orchestrator.apply_frame`  
9. Audit `FrameEvent` + `ChallengeEvent`s  
10. Build public JSON (`quality`, `spoof`, `face`, challenges rail)

---

## 11. Related reading

- High-level product architecture: [`ARCHITECTURE.md`](ARCHITECTURE.md)
- Runbook: [`../README.md`](../README.md)
