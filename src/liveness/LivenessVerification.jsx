import { useCallback, useEffect, useRef, useState } from "react";
import { useFaceLandmarker } from "./useFaceLandmarker";
import {
  CHALLENGE_CATALOG,
  CHALLENGE_COPY,
  CHALLENGE_SECONDS,
  STEPS,
  challengeInstruction,
  getAverageEAR,
  getPitchProxy,
  getYawProxy,
  isFaceCentered,
  lightingStatus,
  resetMotionState,
  sampleLuminance,
  shuffleChallenges,
  updateBlink,
  updateHeadTurn,
  updateNod,
} from "./challenges";
import "./liveness.css";

const ALIGN_MS = 1000;
const CANVAS_W = 720;
const CANVAS_H = 1280;
const LIGHTING_SAMPLE_EVERY = 12;

function drawPortraitVideo(ctx, video, canvasWidth, canvasHeight, mirror = false) {
  const videoAspect = video.videoWidth / video.videoHeight;
  const canvasAspect = canvasWidth / canvasHeight;

  let drawWidth;
  let drawHeight;
  let offsetX;
  let offsetY;

  if (videoAspect > canvasAspect) {
    drawHeight = canvasHeight;
    drawWidth = drawHeight * videoAspect;
    offsetX = (canvasWidth - drawWidth) / 2;
    offsetY = 0;
  } else {
    drawWidth = canvasWidth;
    drawHeight = drawWidth / videoAspect;
    offsetX = 0;
    offsetY = (canvasHeight - drawHeight) / 2;
  }

  if (mirror) {
    ctx.save();
    ctx.translate(canvasWidth, 0);
    ctx.scale(-1, 1);
    ctx.drawImage(video, offsetX, offsetY, drawWidth, drawHeight);
    ctx.restore();
    return;
  }

  ctx.drawImage(video, offsetX, offsetY, drawWidth, drawHeight);
}

function challengeUiState(activeId, passedSet, failedId, id) {
  if (passedSet.has(id)) return "passed";
  if (failedId === id) return "failed";
  if (activeId === id) return "active";
  return "pending";
}

function statusLabel(ui) {
  if (ui === "passed") return "Passed";
  if (ui === "active") return "Active";
  if (ui === "failed") return "Failed";
  return "Pending";
}

function sessionLabel(step, error, captured, confirmed) {
  if (error) return { text: "Session error", tone: "error" };
  if (confirmed) return { text: "Confirmed", tone: "done" };
  if (captured) return { text: "Portrait captured", tone: "done" };
  if (step === STEPS.loading) return { text: "Preparing", tone: "" };
  if (step === STEPS.failed) return { text: "Challenge failed", tone: "error" };
  if (step === STEPS.verified) return { text: "Ready to capture", tone: "done" };
  return { text: "Live Session", tone: "live" };
}

function ShieldIcon() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M12 3l7 3v5c0 4.5-2.9 8.4-7 9.8C7.9 19.4 5 15.5 5 11V6l7-3z"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <path
        d="M9.2 12.2l1.8 1.8 3.8-4"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function EyeIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12z"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinejoin="round"
      />
      <circle cx="12" cy="12" r="2.5" stroke="currentColor" strokeWidth="1.7" />
    </svg>
  );
}

function CameraIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M4 8h3l1.5-2h7L17 8h3a1 1 0 011 1v10a1 1 0 01-1 1H4a1 1 0 01-1-1V9a1 1 0 011-1z"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinejoin="round"
      />
      <circle cx="12" cy="13" r="3.2" stroke="currentColor" strokeWidth="1.7" />
    </svg>
  );
}

function RefreshIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M20 12a8 8 0 10-2.3 5.5"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
      <path
        d="M20 7v5h-5"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function MirrorIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M12 3v18" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      <path
        d="M9 7H5.5a1 1 0 00-1 1v8a1 1 0 001 1H9"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <path
        d="M15 7h3.5a1 1 0 011 1v8a1 1 0 01-1 1H15"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M5 12.5l4.5 4.5L19 7"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function DownloadIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M12 4v10m0 0l-4-4m4 4l4-4"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M5 18h14"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
    </svg>
  );
}

export default function LivenessVerification() {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const animationRef = useRef(null);
  const capturedRef = useRef(false);
  const mirroredRef = useRef(true);

  const stepRef = useRef(STEPS.loading);
  const orderRef = useRef(shuffleChallenges());
  const indexRef = useRef(0);
  const passedRef = useRef(new Set());
  const failedIdRef = useRef(null);
  const deadlineRef = useRef(0);
  const alignSinceRef = useRef(null);
  const motionRef = useRef(resetMotionState());
  const frameCountRef = useRef(0);

  const [step, setStep] = useState(STEPS.loading);
  const [order, setOrder] = useState(() => orderRef.current);
  const [activeIndex, setActiveIndex] = useState(0);
  const [passedIds, setPassedIds] = useState([]);
  const [failedId, setFailedId] = useState(null);
  const [secondsLeft, setSecondsLeft] = useState(CHALLENGE_SECONDS);
  const [instruction, setInstruction] = useState(CHALLENGE_COPY.loading);
  const [facePresent, setFacePresent] = useState(false);
  const [lighting, setLighting] = useState({ level: "ok", message: "" });
  const [capturedImage, setCapturedImage] = useState(null);
  const [confirmed, setConfirmed] = useState(false);
  const [mirrored, setMirrored] = useState(true);
  const [loopKey, setLoopKey] = useState(0);

  const { landmarkerRef, ready, loading, error } = useFaceLandmarker({
    videoRef,
  });

  useEffect(() => {
    mirroredRef.current = mirrored;
  }, [mirrored]);

  const syncInstruction = useCallback((nextStep, idx = indexRef.current) => {
    if (nextStep === STEPS.challenge) {
      const id = orderRef.current[idx];
      setInstruction(
        challengeInstruction(id, idx, orderRef.current.length)
      );
      return;
    }
    if (nextStep === STEPS.failed) {
      setInstruction(CHALLENGE_COPY.timedOut);
      return;
    }
    setInstruction(CHALLENGE_COPY[nextStep] || "");
  }, []);

  const setStepSafe = useCallback(
    (next) => {
      stepRef.current = next;
      setStep(next);
      syncInstruction(next);
    },
    [syncInstruction]
  );

  const beginChallengeAt = useCallback(
    (idx) => {
      indexRef.current = idx;
      setActiveIndex(idx);
      failedIdRef.current = null;
      setFailedId(null);
      motionRef.current = resetMotionState();
      deadlineRef.current = performance.now() + CHALLENGE_SECONDS * 1000;
      setSecondsLeft(CHALLENGE_SECONDS);
      stepRef.current = STEPS.challenge;
      setStep(STEPS.challenge);
      syncInstruction(STEPS.challenge, idx);
    },
    [syncInstruction]
  );

  const passCurrentChallenge = useCallback(() => {
    const id = orderRef.current[indexRef.current];
    passedRef.current.add(id);
    setPassedIds([...passedRef.current]);

    const next = indexRef.current + 1;
    if (next >= orderRef.current.length) {
      deadlineRef.current = 0;
      setStepSafe(STEPS.verified);
      return;
    }
    beginChallengeAt(next);
  }, [beginChallengeAt, setStepSafe]);

  const failCurrentChallenge = useCallback(() => {
    const id = orderRef.current[indexRef.current];
    failedIdRef.current = id;
    setFailedId(id);
    deadlineRef.current = 0;
    setStepSafe(STEPS.failed);
  }, [setStepSafe]);

  const retryFailedChallenge = useCallback(() => {
    if (stepRef.current !== STEPS.failed) return;
    beginChallengeAt(indexRef.current);
    setLoopKey((k) => k + 1);
  }, [beginChallengeAt]);

  useEffect(() => {
    if (error) {
      setStepSafe(STEPS.loading);
      setInstruction(CHALLENGE_COPY.failed);
      return;
    }
    if (ready && stepRef.current === STEPS.loading) {
      setStepSafe(STEPS.aligning);
    }
  }, [ready, error, setStepSafe]);

  // Countdown tick while a challenge is active
  useEffect(() => {
    if (step !== STEPS.challenge) return undefined;
    const tick = () => {
      const left = Math.max(
        0,
        Math.ceil((deadlineRef.current - performance.now()) / 1000)
      );
      setSecondsLeft(left);
    };
    tick();
    const id = setInterval(tick, 200);
    return () => clearInterval(id);
  }, [step, activeIndex, loopKey]);

  useEffect(() => {
    if (!ready || capturedImage) return undefined;
    if (step === STEPS.failed) return undefined;

    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas) return undefined;

    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    let lastUiFace = null;

    const detect = () => {
      if (capturedRef.current) return;

      if (!video || video.readyState < 2 || !landmarkerRef.current) {
        animationRef.current = requestAnimationFrame(detect);
        return;
      }

      canvas.width = CANVAS_W;
      canvas.height = CANVAS_H;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      drawPortraitVideo(
        ctx,
        video,
        canvas.width,
        canvas.height,
        mirroredRef.current
      );

      frameCountRef.current += 1;
      if (frameCountRef.current % LIGHTING_SAMPLE_EVERY === 0) {
        const luma = sampleLuminance(ctx, canvas.width, canvas.height);
        const next = lightingStatus(luma);
        setLighting((prev) =>
          prev.level === next.level && prev.message === next.message
            ? prev
            : next
        );
      }

      const results = landmarkerRef.current.detectForVideo(
        video,
        performance.now()
      );

      const landmarks = results.faceLandmarks?.[0];
      const currentStep = stepRef.current;

      if (!landmarks) {
        alignSinceRef.current = null;
        if (lastUiFace !== false) {
          lastUiFace = false;
          setFacePresent(false);
        }
        if (
          currentStep === STEPS.aligning ||
          currentStep === STEPS.challenge
        ) {
          setInstruction(CHALLENGE_COPY.noFace);
        }
        animationRef.current = requestAnimationFrame(detect);
        return;
      }

      if (lastUiFace !== true) {
        lastUiFace = true;
        setFacePresent(true);
      }

      if (currentStep === STEPS.aligning) {
        if (isFaceCentered(landmarks) && lightingStatus(
          sampleLuminance(ctx, canvas.width, canvas.height)
        ).level === "ok") {
          if (alignSinceRef.current == null) {
            alignSinceRef.current = performance.now();
          } else if (performance.now() - alignSinceRef.current >= ALIGN_MS) {
            beginChallengeAt(0);
          } else {
            setInstruction(CHALLENGE_COPY.aligning);
          }
        } else {
          alignSinceRef.current = null;
          setInstruction(CHALLENGE_COPY.aligning);
        }
      } else if (currentStep === STEPS.challenge) {
        if (performance.now() > deadlineRef.current) {
          failCurrentChallenge();
          animationRef.current = requestAnimationFrame(detect);
          return;
        }

        const id = orderRef.current[indexRef.current];
        setInstruction(
          challengeInstruction(id, indexRef.current, orderRef.current.length)
        );

        let passed = false;
        if (id === "blink") {
          passed = updateBlink(motionRef.current, getAverageEAR(landmarks));
        } else if (id === "nod") {
          passed = updateNod(motionRef.current, getPitchProxy(landmarks));
        } else if (id === "turnLeft") {
          passed = updateHeadTurn(
            motionRef.current,
            getYawProxy(landmarks),
            "left"
          );
        } else if (id === "turnRight") {
          passed = updateHeadTurn(
            motionRef.current,
            getYawProxy(landmarks),
            "right"
          );
        }

        if (passed) {
          passCurrentChallenge();
        }
      } else if (currentStep === STEPS.verified) {
        setInstruction(CHALLENGE_COPY.verified);
      }

      animationRef.current = requestAnimationFrame(detect);
    };

    animationRef.current = requestAnimationFrame(detect);

    return () => {
      cancelAnimationFrame(animationRef.current);
    };
  }, [
    ready,
    landmarkerRef,
    capturedImage,
    loopKey,
    step,
    beginChallengeAt,
    failCurrentChallenge,
    passCurrentChallenge,
  ]);

  const capturePhoto = () => {
    if (stepRef.current !== STEPS.verified) return;
    if (passedRef.current.size < orderRef.current.length) return;
    const video = videoRef.current;
    if (!video) return;

    const captureCanvas = document.createElement("canvas");
    captureCanvas.width = CANVAS_W;
    captureCanvas.height = CANVAS_H;
    const ctx = captureCanvas.getContext("2d");
    drawPortraitVideo(
      ctx,
      video,
      captureCanvas.width,
      captureCanvas.height,
      mirroredRef.current
    );
    const dataUrl = captureCanvas.toDataURL("image/jpeg", 0.92);
    capturedRef.current = true;
    cancelAnimationFrame(animationRef.current);
    setConfirmed(false);
    setCapturedImage(dataUrl);
    setInstruction("Review your portrait, then confirm or retake");
  };

  const retakePhoto = () => {
    capturedRef.current = false;
    setCapturedImage(null);
    setConfirmed(false);
    setInstruction(CHALLENGE_COPY.verified);
    setLoopKey((k) => k + 1);
  };

  const confirmPhoto = () => {
    if (!capturedImage) return;
    setConfirmed(true);
    setInstruction("Portrait confirmed for verification");
  };

  const downloadPortrait = () => {
    if (!capturedImage) return;
    const a = document.createElement("a");
    a.href = capturedImage;
    a.download = `verifly-portrait-${Date.now()}.jpg`;
    a.click();
  };

  const restartSession = () => {
    capturedRef.current = false;
    setCapturedImage(null);
    setConfirmed(false);
    const nextOrder = shuffleChallenges();
    orderRef.current = nextOrder;
    setOrder(nextOrder);
    indexRef.current = 0;
    setActiveIndex(0);
    passedRef.current = new Set();
    setPassedIds([]);
    failedIdRef.current = null;
    setFailedId(null);
    deadlineRef.current = 0;
    alignSinceRef.current = null;
    motionRef.current = resetMotionState();
    setSecondsLeft(CHALLENGE_SECONDS);
    setLighting({ level: "ok", message: "" });
    if (ready) {
      setStepSafe(STEPS.aligning);
      setLoopKey((k) => k + 1);
    } else {
      setStepSafe(STEPS.loading);
    }
  };

  const verified = step === STEPS.verified;
  const session = sessionLabel(step, error, !!capturedImage, confirmed);
  const showLive = !capturedImage;
  const activeId =
    step === STEPS.challenge || step === STEPS.failed
      ? order[activeIndex]
      : null;
  const passedSet = new Set(passedIds);
  const timerActive = step === STEPS.challenge;
  const timerUrgent = timerActive && secondsLeft <= 3;

  let ovalClass = "lv-oval";
  if (verified) ovalClass += " is-verified";
  else if (step === STEPS.challenge) ovalClass += " is-active";
  else if (step === STEPS.failed) ovalClass += " is-failed";
  else if (facePresent) ovalClass += " is-tracking";

  return (
    <div className="lv">
      <header className="lv-header">
        <div className="lv-brand-row">
          <span className="lv-logo">verifly</span>
          <span className="lv-brand-divider" aria-hidden="true" />
          <span className="lv-brand-label">Live access check</span>
        </div>
        <div className="lv-session" role="status">
          <span
            className={`lv-session-dot ${
              session.tone === "live"
                ? "is-live"
                : session.tone === "error"
                  ? "is-error"
                  : session.tone === "done"
                    ? "is-done"
                    : ""
            }`}
          />
          {session.text}
        </div>
      </header>

      <div className="lv-main">
        <div className="lv-card">
          <aside className="lv-rail">
            <div className="lv-rail-intro">
              <div className="lv-shield">
                <ShieldIcon />
              </div>
              <div>
                <h2>Complete all challenges</h2>
                <p>
                  Challenges are shuffled each session. Pass each one before the
                  timer ends to unlock capture.
                </p>
              </div>
            </div>

            <ol className="lv-challenges">
              {order.map((id, i) => {
                const meta = CHALLENGE_CATALOG[id];
                const ui = challengeUiState(activeId, passedSet, failedId, id);
                return (
                  <li
                    key={`${id}-${i}`}
                    className={`lv-challenge ${
                      ui === "active"
                        ? "is-active"
                        : ui === "passed"
                          ? "is-passed"
                          : ui === "failed"
                            ? "is-failed"
                            : ""
                    }`}
                  >
                    <span className="lv-challenge-index" aria-hidden="true">
                      {ui === "passed" ? <CheckIcon /> : i + 1}
                    </span>
                    <div className="lv-challenge-meta">
                      <span className="lv-challenge-title">{meta.title}</span>
                      <span className="lv-challenge-desc">{meta.desc}</span>
                    </div>
                    <span
                      className={`lv-badge ${
                        ui === "active"
                          ? "is-active"
                          : ui === "passed"
                            ? "is-passed"
                            : ui === "failed"
                              ? "is-failed"
                              : ""
                      }`}
                    >
                      {statusLabel(ui)}
                    </span>
                  </li>
                );
              })}
            </ol>

            <div className="lv-hint">
              <strong>Tip.</strong> Order is random. Complete the active
              challenge before the timer runs out — you can retry a failed step
              without restarting the whole session.
            </div>
          </aside>

          <section className="lv-stage-col">
            {lighting.level !== "ok" && showLive && (
              <div className={`lv-lighting is-${lighting.level}`} role="status">
                {lighting.message}
              </div>
            )}

            <div className="lv-stage">
              <video
                ref={videoRef}
                className="lv-video"
                playsInline
                muted
                autoPlay
              />

              {showLive ? (
                <>
                  <canvas ref={canvasRef} className="lv-canvas" />
                  <div className="lv-vignette" aria-hidden="true" />
                  <div className={ovalClass} aria-hidden="true" />
                </>
              ) : (
                <>
                  <canvas
                    ref={canvasRef}
                    className="lv-canvas"
                    style={{ visibility: "hidden" }}
                  />
                  <img
                    src={capturedImage}
                    alt="Captured portrait"
                    className="lv-captured-img"
                  />
                  <span className="lv-captured-badge">Captured</span>
                </>
              )}

              {timerActive && (
                <div
                  className={`lv-timer ${timerUrgent ? "is-urgent" : ""}`}
                  aria-live="polite"
                >
                  {secondsLeft}s
                </div>
              )}

              <div className="lv-stage-tools">
                <button
                  type="button"
                  className={`lv-stage-tool ${mirrored ? "is-on" : ""}`}
                  onClick={() => setMirrored((v) => !v)}
                  aria-pressed={mirrored}
                  aria-label={mirrored ? "Disable mirror" : "Mirror face"}
                  title={mirrored ? "Mirror on" : "Mirror off"}
                >
                  <MirrorIcon />
                </button>
                <button
                  type="button"
                  className="lv-stage-tool"
                  onClick={restartSession}
                  aria-label="Restart liveness check"
                  title="Restart"
                >
                  <RefreshIcon />
                </button>
              </div>

              {(loading || step === STEPS.loading) && !error && showLive && (
                <div className="lv-loader">
                  <div className="lv-spinner" />
                  <span>Preparing camera…</span>
                </div>
              )}
            </div>

            <p
              className={`lv-instruction ${
                error || step === STEPS.failed ? "is-error" : ""
              }`}
              role="status"
              aria-live="polite"
            >
              {!error && step !== STEPS.failed && <EyeIcon />}
              {instruction}
            </p>

            <div className="lv-actions">
              {step === STEPS.failed && showLive ? (
                <button
                  type="button"
                  className="lv-btn lv-btn-primary"
                  onClick={retryFailedChallenge}
                >
                  <RefreshIcon />
                  Retry this challenge
                </button>
              ) : showLive ? (
                <button
                  type="button"
                  className="lv-btn lv-btn-primary"
                  disabled={!verified}
                  onClick={capturePhoto}
                >
                  <CameraIcon />
                  Capture Portrait
                </button>
              ) : (
                <>
                  <button
                    type="button"
                    className="lv-btn lv-btn-secondary"
                    onClick={retakePhoto}
                    disabled={confirmed}
                  >
                    <RefreshIcon />
                    Retake
                  </button>
                  {!confirmed ? (
                    <button
                      type="button"
                      className="lv-btn lv-btn-primary"
                      onClick={confirmPhoto}
                    >
                      <CheckIcon />
                      Confirm
                    </button>
                  ) : (
                    <button
                      type="button"
                      className="lv-btn lv-btn-primary"
                      onClick={downloadPortrait}
                    >
                      <DownloadIcon />
                      Download
                    </button>
                  )}
                </>
              )}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
