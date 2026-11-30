# Verifly Liveness — Architecture Guide

This document explains how the system works in **plain language** and in **technical detail**, with diagrams you can paste into GitHub, Notion, or any Mermaid viewer.

---

## 1. What is this product?

**Verifly** checks that a real person is in front of the camera — not a photo, video, or mask — before allowing a portrait capture.

### Everyday analogy

Think of airport security, but digital:

1. You stand in the frame (align your face).
2. An officer asks you to do random actions (blink, nod, smile…).
3. Only if you pass all actions do they take your photo.
4. A central computer keeps the official record — not your phone’s memory alone.

In Verifly:

| Airport idea | Verifly |
|---|---|
| You | User in the browser |
| Camera desk | React web UI |
| Security officer / rules | Python API on the server |
| ID actions | Challenges (blink, nod, smile, …) |
| Face spotting | YOLO model |
| Fine face movements | MediaPipe landmarks |
| Photo on file | Captured portrait + audit log |

### Why the server decides (not the browser)

If the browser alone said “you passed,” someone could cheat by editing the webpage.

So the browser only **sends camera frames**. The **server** decides pass/fail and writes the official result.

```mermaid
flowchart LR
  User[You] --> Browser[Web page]
  Browser -->|Send pictures| Server[Verifly server]
  Server -->|Tell what to do next| Browser
  Server --> Record[Official record]
```

---

## 2. Big picture (user flow)

```mermaid
flowchart TD
  A[Open Verifly page] --> B[Allow camera]
  B --> C[Center face in oval]
  C --> D[Do challenge 1]
  D --> E[Do challenge 2]
  E --> F[Do more challenges...]
  F --> G{All passed?}
  G -->|No / timeout| H[Retry that step]
  H --> D
  G -->|Yes| I[Capture portrait]
  I --> J[Confirm or retake]
  J --> K[Done — verified]
```

### What you see on screen

- **Left side:** list of challenges (Pending → Active → Passed)
- **Right side:** live camera, timer, instructions
- After success: same camera area shows your captured photo (Retake / Confirm)

---

## 3. System context (Technical)

```mermaid
flowchart TB
  subgraph clients [Clients]
    WebUI[React Verifly UI]
    LabCam[cv2 Lab Harness]
  end

  subgraph edge [API Edge]
    FastAPI[FastAPI Gateway]
    AuthN[API Key Middleware]
    CORS[CORS Middleware]
  end

  subgraph domain [Domain Layer]
    Sessions[SessionService]
    Challenges[ChallengeOrchestrator]
    Policy[LivenessPolicy]
    Audit[AuditService]
  end

  subgraph inference [Inference Layer]
    Pipeline[FramePipeline]
    YOLO[YoloFaceDetector]
    Landmarks[LandmarkExtractor]
    Quality[QualityAssessor]
    Spoof[AntiSpoofDetector]
  end

  subgraph data [Persistence]
    DB[(SQLite / Postgres)]
    Models[(Model files)]
    Artifacts[(Portrait artifacts)]
  end

  WebUI -->|HTTPS JSON frames| FastAPI
  LabCam -->|local frames| Pipeline
  FastAPI --> CORS --> AuthN --> Sessions
  Sessions --> Challenges
  Sessions --> Pipeline
  Pipeline --> YOLO
  Pipeline --> Quality
  Pipeline --> Spoof
  Pipeline --> Landmarks
  Challenges --> Policy
  Sessions --> Audit
  Audit --> DB
  Pipeline --> Models
  Sessions --> Artifacts
```

### Components in one sentence each

| Piece | Role |
|---|---|
| **React UI** (`src/liveness`) | Capture camera frames, show challenges, mirror/capture UX |
| **FastAPI** (`backend/app`) | Sessions, frame ingest, verdicts, audit |
| **FramePipeline** | Detect face → quality → anti-spoof → landmarks → gesture |
| **YOLO** | Find the face box in the image |
| **MediaPipe Face Landmarker** | 468-point face mesh for blink/nod/smile/etc. |
| **SQLite** | Session + event history (swap to Postgres later) |
| **Lab harness** (`scripts/lab_webcam.py`) | Same pipeline on a local webcam for ops testing |

---

## 4. Runtime sequence (Technical)

What happens on every ~120ms frame from the browser:

```mermaid
sequenceDiagram
  participant UI as React UI
  participant API as FastAPI
  participant Svc as SessionService
  participant Pipe as FramePipeline
  participant Orch as ChallengeOrchestrator
  participant DB as SQLite

  UI->>API: POST /v1/sessions
  API->>Svc: create_session
  Svc->>DB: insert session + shuffled challenges
  API-->>UI: session_id + challenge list

  loop Every frame
    UI->>API: POST /v1/sessions/{id}/frames/json
    API->>Svc: process_frame
    Svc->>Pipe: analyze(frame, activeChallenge)
    Pipe-->>Svc: face, quality, spoof, gesture_passed
    Svc->>Orch: apply_frame
    Orch-->>Svc: new status / timer / instruction
    Svc->>DB: audit frame + challenge events
    API-->>UI: updated session state
  end

  UI->>API: POST .../capture
  UI->>API: POST .../confirm
  UI->>API: GET .../result
```

---

## 5. Session state machine

```mermaid
stateDiagram-v2
  [*] --> Created
  Created --> Aligning: start
  Aligning --> ChallengeActive: faceStable_and_qualityOK
  ChallengeActive --> ChallengePassed: gestureVerified
  ChallengePassed --> ChallengeActive: nextShuffledChallenge
  ChallengePassed --> Verified: allDone_and_spoofOK
  ChallengeActive --> ChallengeFailed: timeout_or_policyFail
  ChallengeFailed --> ChallengeActive: retrySameStep
  Verified --> Captured: clientCaptures
  Captured --> Confirmed: clientConfirms
  Captured --> Verified: retake
  Confirmed --> [*]
```

### Challenge catalog (server-owned)

Each new session randomly picks **N** challenges (default **6**) from:

| ID | User action |
|---|---|
| `blink` | Blink once |
| `blinkTwice` | Blink twice |
| `nod` | Look down, return |
| `lookUp` | Look up, return |
| `turnLeft` | Turn head left, return |
| `turnRight` | Turn head right, return |
| `smile` | Smile and hold |
| `mouthOpen` | Open mouth, then close |

Gestures use **relative baselines** (compare to your neutral face), so smile/mouth-open work across different face shapes.

---

## 6. Inference pipeline (Technical)

```mermaid
flowchart LR
  Frame[Camera frame BGR] --> YOLO[YOLO face detect]
  YOLO -->|face box| Q[Quality check]
  Q --> S[Anti-spoof score]
  S --> LM[MediaPipe landmarks]
  LM --> G[Gesture updater]
  G --> Out[FrameAnalysis]

  Q -.->|dark blur small| Reject[Block progress]
  S -.->|low live score| Reject
```

### Stage details

1. **YOLO** — bounding box + confidence; single-face gate.
2. **Quality** — luminance, blur (Laplacian variance), face size ratio.
3. **Anti-spoof** — heuristic texture/color/entropy score (pluggable for ONNX later).
4. **Landmarks** — MediaPipe **Tasks** `FaceLandmarker` (modern `mediapipe` has no `mp.solutions`).
5. **Gestures** — EAR (blink), pitch (nod/look-up), yaw (turns), MAR/smile score (mouth).

Models load once at API startup (`lifespan`). Analysis runs under a lock for thread safety.

---

## 7. Repository layout

```text
liveness-detection/
├── src/liveness/              # React UI (presentation only)
│   ├── LivenessVerification.jsx
│   ├── api.js                 # talks to FastAPI
│   └── liveness.css
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI entry + CORS + lifespan
│   │   ├── api/routes/        # health, sessions, frames, results
│   │   ├── core/              # config, security, logging, errors
│   │   ├── domain/            # session, orchestrator, policy, audit
│   │   ├── inference/         # YOLO, landmarks, quality, spoof, geometry
│   │   ├── adapters/          # DB + artifact storage
│   │   └── schemas/           # Pydantic DTOs
│   ├── configs/               # default.yaml, production.yaml
│   ├── models/                # YOLO weights / landmarker task
│   └── data/                  # SQLite + portraits (gitignored)
├── scripts/
│   ├── run.sh / run.ps1       # Linux + Windows starters
│   ├── download_models.py
│   └── lab_webcam.py          # cv2 + same pipeline
├── docs/ARCHITECTURE.md       # this file
├── docker-compose.yml
└── pyproject.toml
```

---

## 8. API map

| Method | Path | Who calls it | Purpose |
|--------|------|--------------|---------|
| `GET` | `/health` | UI / ops | Service + model status |
| `POST` | `/v1/sessions` | UI | Create shuffled session |
| `GET` | `/v1/sessions/{id}` | UI | Poll state |
| `POST` | `/v1/sessions/{id}/frames/json` | UI | Send base64 frame |
| `POST` | `/v1/sessions/{id}/frames` | tools | Multipart frame |
| `POST` | `/v1/sessions/{id}/retry` | UI | Retry failed challenge |
| `POST` | `/v1/sessions/{id}/capture` | UI | Store portrait |
| `POST` | `/v1/sessions/{id}/confirm` | UI | Finalize |
| `GET` | `/v1/sessions/{id}/result` | UI / integrators | Verdict payload |

All mutating routes require header: `X-API-Key`.

---

## 9. Data model (Technical)

```mermaid
erDiagram
  SESSION ||--o{ CHALLENGE_EVENT : has
  SESSION ||--o{ FRAME_EVENT : has
  SESSION ||--o{ ARTIFACT : has

  SESSION {
    string id PK
    string status
    string challenge_order
    int active_index
    string passed_challenges
    float spoof_score
    string verdict
    string portrait_path
  }

  CHALLENGE_EVENT {
    int id PK
    string session_id FK
    string event_type
    string challenge
    string detail
  }

  FRAME_EVENT {
    int id PK
    string session_id FK
    int face_count
    bool quality_ok
    float spoof_score
    float luminance
  }

  ARTIFACT {
    int id PK
    string session_id FK
    string kind
    string path
  }
```

---

## 10. Security & ops baseline

```mermaid
flowchart TB
  Client --> APIKey[X-API-Key check]
  APIKey --> CORS[Origin allowlist]
  CORS --> Size[Max frame size / dimension]
  Size --> Domain[Domain logic]
  Domain --> Audit[Append-only events]
```

- API key on write routes  
- CORS for local Vite / configured origins  
- Frame size and dimension limits  
- Structured logs + unhandled-error JSON responses  
- Secrets via `.env` (see `.env.example`)  
- Model files downloaded/copied by `scripts/download_models.py`

---

## 11. How to run (quick)

**Linux / macOS**

```bash
./scripts/run.sh              # API + UI
./scripts/run.sh --api-only   # API only
./scripts/run.sh --lab        # cv2 webcam lab
```

**Windows**

```powershell
.\scripts\run.ps1
.\scripts\run.ps1 -ApiOnly
.\scripts\run.ps1 -Lab
```

**Health check**

```bash
curl http://127.0.0.1:8000/health
```

Confirm `models.landmarks` is `true` (Face Landmarker loaded).

---

## 12. Authority boundary (important)

```mermaid
flowchart LR
  subgraph browser [Browser — not authoritative]
    Cam[Camera]
    UI[Challenge UI]
    Hint[Optional local hints]
  end

  subgraph server [Server — authoritative]
    Decide[Pass / fail / timeout]
    Verdict[Final verdict]
    Store[Audit + portrait]
  end

  Cam --> UI
  UI -->|frames| Decide
  Decide --> Verdict
  Verdict --> Store
  Decide -->|instruction + timer| UI
```

**Rule of thumb:** if it affects trust (challenge pass, spoof, final verdict), it belongs on the **server**.

---

## 13. Glossary

| Term | Meaning |
|---|---|
| **Liveness** | Proof a live person is present now |
| **Challenge** | A required face action |
| **EAR** | Eye Aspect Ratio — used for blinks |
| **Pitch / Yaw** | Head up-down / left-right proxies from landmarks |
| **MAR** | Mouth Aspect Ratio — mouth open/close |
| **Anti-spoof** | Score that a face looks live vs print/screen |
| **Session** | One verification attempt with its own challenge order |

---

## 14. Related files

- Deep dive — `process_frame` / `analyze` / `apply_frame`: [`INTERNAL_EXECUTION.md`](INTERNAL_EXECUTION.md)
- Product README: [`README.md`](../README.md)
- Default config: [`backend/configs/default.yaml`](../backend/configs/default.yaml)
- UI entry: [`src/liveness/LivenessVerification.jsx`](../src/liveness/LivenessVerification.jsx)
- API entry: [`backend/app/main.py`](../backend/app/main.py)
