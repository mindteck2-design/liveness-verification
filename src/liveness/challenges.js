/** MediaPipe face landmark indices */
export const LM = {
  noseTip: 1,
  leftEyeOuter: 33,
  leftEyeInner: 133,
  rightEyeOuter: 263,
  rightEyeInner: 362,
  leftEAR: [33, 160, 158, 133, 153, 144],
  rightEAR: [362, 385, 387, 263, 373, 380],
};

export const CHALLENGE_SECONDS = 10;

export const CHALLENGE_CATALOG = {
  blink: {
    id: "blink",
    title: "Blink",
    desc: "Close and open your eyes once",
  },
  nod: {
    id: "nod",
    title: "Nod",
    desc: "Look down briefly, then return to center",
  },
  turnLeft: {
    id: "turnLeft",
    title: "Turn left",
    desc: "Turn your head left, then face forward",
  },
  turnRight: {
    id: "turnRight",
    title: "Turn right",
    desc: "Turn your head right, then face forward",
  },
};

export const ALL_CHALLENGE_IDS = Object.keys(CHALLENGE_CATALOG);

export const distance = (a, b) =>
  Math.sqrt((a.x - b.x) ** 2 + (a.y - b.y) ** 2);

export const getEyeAspectRatio = (landmarks, indices) => {
  const [p1, p2, p3, p4, p5, p6] = indices.map((i) => landmarks[i]);
  const vertical1 = distance(p2, p6);
  const vertical2 = distance(p3, p5);
  const horizontal = distance(p1, p4);
  if (horizontal === 0) return 0;
  return (vertical1 + vertical2) / (2.0 * horizontal);
};

export const getAverageEAR = (landmarks) => {
  const left = getEyeAspectRatio(landmarks, LM.leftEAR);
  const right = getEyeAspectRatio(landmarks, LM.rightEAR);
  return (left + right) / 2;
};

/** Pitch proxy: positive when nose drops relative to eyes (nod down). */
export const getPitchProxy = (landmarks) => {
  const nose = landmarks[LM.noseTip];
  const leftEye = landmarks[LM.leftEyeOuter];
  const rightEye = landmarks[LM.rightEyeOuter];
  const eyeMidY = (leftEye.y + rightEye.y) / 2;
  return nose.y - eyeMidY;
};

/**
 * Yaw proxy in image space: nose relative to eye midpoint.
 * Positive ≈ subject turned to their left (nose toward image right).
 * Negative ≈ subject turned to their right (nose toward image left).
 */
export const getYawProxy = (landmarks) => {
  const nose = landmarks[LM.noseTip];
  const leftEye = landmarks[LM.leftEyeOuter];
  const rightEye = landmarks[LM.rightEyeOuter];
  const eyeMidX = (leftEye.x + rightEye.x) / 2;
  return nose.x - eyeMidX;
};

export const isFaceCentered = (landmarks, tolerance = 0.18) => {
  const nose = landmarks[LM.noseTip];
  const dx = Math.abs(nose.x - 0.5);
  const dy = Math.abs(nose.y - 0.42);
  return dx < tolerance && dy < tolerance;
};

export const shuffleChallenges = (ids = ALL_CHALLENGE_IDS) => {
  const arr = [...ids];
  for (let i = arr.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [arr[i], arr[j]] = [arr[j], arr[i]];
  }
  return arr;
};

export const challengeInstruction = (id, index, total) => {
  const meta = CHALLENGE_CATALOG[id];
  const n = index + 1;
  if (!meta) return `Challenge ${n} of ${total}`;
  const action =
    id === "blink"
      ? "Blink once"
      : id === "nod"
        ? "Nod once"
        : id === "turnLeft"
          ? "Turn your head left"
          : "Turn your head right";
  return `Challenge ${n} of ${total} — ${action}`;
};

/**
 * Blink detector: close then open while EAR dips below threshold.
 * Mutates `state` — { eyesClosed: boolean }.
 */
export const updateBlink = (state, ear, threshold = 0.2) => {
  if (ear < threshold) {
    state.eyesClosed = true;
    return false;
  }
  if (state.eyesClosed) {
    state.eyesClosed = false;
    return true;
  }
  return false;
};

/**
 * Nod detector: pitch rises (down) past threshold then returns near baseline.
 * Mutates `state` — { baseline, phase: 'idle'|'down', armedAt }.
 */
export const updateNod = (
  state,
  pitch,
  { downDelta = 0.035, returnSlack = 0.018, minDownMs = 120 } = {}
) => {
  if (state.baseline == null) {
    state.baseline = pitch;
    state.phase = "idle";
    return false;
  }

  if (state.phase === "idle") {
    state.baseline = state.baseline * 0.95 + pitch * 0.05;
  }

  const delta = pitch - state.baseline;

  if (state.phase === "idle") {
    if (delta > downDelta) {
      state.phase = "down";
      state.armedAt = performance.now();
    }
    return false;
  }

  const heldLongEnough = performance.now() - (state.armedAt || 0) >= minDownMs;
  if (heldLongEnough && delta < returnSlack) {
    state.phase = "idle";
    state.baseline = pitch;
    return true;
  }

  if (delta < -downDelta) {
    state.phase = "idle";
  }

  return false;
};

/**
 * Head-turn detector toward `direction` ('left' | 'right'), then return to center.
 * Mutates `state` — { baseline, phase: 'idle'|'turned', armedAt }.
 */
export const updateHeadTurn = (
  state,
  yaw,
  direction,
  { turnDelta = 0.028, returnSlack = 0.012, minTurnMs = 180 } = {}
) => {
  if (state.baseline == null) {
    state.baseline = yaw;
    state.phase = "idle";
    return false;
  }

  if (state.phase === "idle") {
    state.baseline = state.baseline * 0.92 + yaw * 0.08;
  }

  const delta = yaw - state.baseline;
  const toward =
    direction === "left" ? delta > turnDelta : delta < -turnDelta;
  const opposite =
    direction === "left" ? delta < -turnDelta : delta > turnDelta;

  if (state.phase === "idle") {
    if (toward) {
      state.phase = "turned";
      state.armedAt = performance.now();
    }
    return false;
  }

  const heldLongEnough = performance.now() - (state.armedAt || 0) >= minTurnMs;
  if (heldLongEnough && Math.abs(delta) < returnSlack) {
    state.phase = "idle";
    state.baseline = yaw;
    return true;
  }

  if (opposite) {
    state.phase = "idle";
  }

  return false;
};

export const resetMotionState = () => ({
  eyesClosed: false,
  baseline: null,
  phase: "idle",
  armedAt: 0,
});

/**
 * Average luminance 0–255 from canvas ImageData (samples every Nth pixel).
 */
export const sampleLuminance = (ctx, width, height, step = 12) => {
  try {
    const { data } = ctx.getImageData(0, 0, width, height);
    let sum = 0;
    let count = 0;
    for (let i = 0; i < data.length; i += 4 * step) {
      sum += 0.2126 * data[i] + 0.7152 * data[i + 1] + 0.0722 * data[i + 2];
      count += 1;
    }
    return count ? sum / count : 128;
  } catch {
    return 128;
  }
};

export const lightingStatus = (luma) => {
  if (luma < 45) return { level: "dark", message: "Lighting too dark — face a brighter area" };
  if (luma > 210) return { level: "bright", message: "Lighting too bright — reduce glare" };
  return { level: "ok", message: "" };
};

export const STEPS = {
  loading: "loading",
  aligning: "aligning",
  challenge: "challenge",
  failed: "failed",
  verified: "verified",
};

export const CHALLENGE_COPY = {
  loading: "Preparing camera…",
  aligning: "Position your face in the frame",
  verified: "Liveness verified — you may capture a portrait",
  noFace: "No face detected — center yourself in the oval",
  failed: "Camera or model initialization failed",
  timedOut: "Challenge timed out — retry this step",
};
