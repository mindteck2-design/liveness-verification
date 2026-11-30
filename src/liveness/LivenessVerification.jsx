import { useCallback, useEffect, useRef, useState } from "react";
import {
  capturePortrait,
  confirmPortrait,
  createSession,
  getHealth,
  postFrameJson,
  retryChallenge,
} from "./api";
import "./liveness.css";

const FRAME_INTERVAL_MS = 120;

function statusLabel(ui) {
  if (ui === "passed") return "Passed";
  if (ui === "active") return "Active";
  if (ui === "failed") return "Failed";
  return "Pending";
}

function sessionPill(status, error, confirmed) {
  if (error) return { text: "Session error", tone: "error" };
  if (confirmed) return { text: "Confirmed", tone: "done" };
  if (status === "captured") return { text: "Portrait captured", tone: "done" };
  if (status === "verified") return { text: "Ready to capture", tone: "done" };
  if (status === "challenge_failed") return { text: "Challenge failed", tone: "error" };
  if (!status || status === "created") return { text: "Preparing", tone: "" };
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
      <path d="M20 12a8 8 0 10-2.3 5.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      <path d="M20 7v5h-5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function MirrorIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M12 3v18" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      <path d="M9 7H5.5a1 1 0 00-1 1v8a1 1 0 001 1H9" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
      <path d="M15 7h3.5a1 1 0 011 1v8a1 1 0 01-1 1H15" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M5 12.5l4.5 4.5L19 7" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function DownloadIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M12 4v10m0 0l-4-4m4 4l4-4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M5 18h14" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

function grabFrameDataUrl(video, mirrored) {
  const w = 480;
  const h = Math.round((video.videoHeight / video.videoWidth) * w) || 640;
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (mirrored) {
    ctx.translate(w, 0);
    ctx.scale(-1, 1);
  }
  ctx.drawImage(video, 0, 0, w, h);
  return canvas.toDataURL("image/jpeg", 0.72);
}

export default function LivenessVerification() {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const sessionIdRef = useRef(null);
  const inFlightRef = useRef(false);
  const mirroredRef = useRef(true);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [mirrored, setMirrored] = useState(true);
  const [session, setSession] = useState(null);
  const [capturedImage, setCapturedImage] = useState(null);
  const [confirmed, setConfirmed] = useState(false);
  const [apiReady, setApiReady] = useState(false);

  useEffect(() => {
    mirroredRef.current = mirrored;
  }, [mirrored]);

  const applySession = useCallback((data) => {
    setSession(data);
    sessionIdRef.current = data.session_id;
  }, []);

  const startSession = useCallback(async (signal) => {
    setLoading(true);
    setError(null);
    setCapturedImage(null);
    setConfirmed(false);
    try {
      const health = await getHealth();
      if (signal?.aborted) return;
      setApiReady(!!health?.models);
      const data = await createSession();
      if (signal?.aborted) return;
      applySession(data);

      // Stop any previous stream before opening a new one (avoids play() AbortError)
      streamRef.current?.getTracks().forEach((t) => t.stop());
      streamRef.current = null;

      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user", width: 720, height: 1280 },
        audio: false,
      });
      if (signal?.aborted) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      streamRef.current = stream;
      const video = videoRef.current;
      if (video) {
        video.srcObject = stream;
        try {
          await video.play();
        } catch (playErr) {
          // React StrictMode remount / new load can abort play — ignore that race
          if (playErr?.name !== "AbortError") throw playErr;
        }
      }
      if (!signal?.aborted) setLoading(false);
    } catch (err) {
      if (signal?.aborted) return;
      console.error(err);
      setError(err.message || "Failed to start liveness session");
      setLoading(false);
    }
  }, [applySession]);

  useEffect(() => {
    const controller = new AbortController();
    startSession(controller.signal);
    return () => {
      controller.abort();
      streamRef.current?.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
      if (videoRef.current) videoRef.current.srcObject = null;
    };
  }, [startSession]);

  // Server-authoritative frame loop
  useEffect(() => {
    if (loading || error || capturedImage || !sessionIdRef.current) return undefined;

    const tick = async () => {
      const video = videoRef.current;
      if (!video || video.readyState < 2 || inFlightRef.current) return;
      if (session?.status === "challenge_failed") return;
      if (session?.status === "confirmed") return;

      inFlightRef.current = true;
      try {
        const dataUrl = grabFrameDataUrl(video, mirroredRef.current);
        const next = await postFrameJson(
          sessionIdRef.current,
          dataUrl,
          Date.now()
        );
        applySession(next);
      } catch (err) {
        console.error(err);
        setError(err.message || "Frame processing failed");
      } finally {
        inFlightRef.current = false;
      }
    };

    let cancelled = false;
    let timer = null;
    const loop = async () => {
      if (cancelled) return;
      await tick();
      if (!cancelled) timer = setTimeout(loop, FRAME_INTERVAL_MS);
    };
    timer = setTimeout(loop, FRAME_INTERVAL_MS);
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [loading, error, capturedImage, session?.status, applySession]);

  const onCapture = async () => {
    if (session?.status !== "verified") return;
    const video = videoRef.current;
    if (!video || !sessionIdRef.current) return;
    const dataUrl = grabFrameDataUrl(video, mirroredRef.current);
    try {
      const next = await capturePortrait(sessionIdRef.current, dataUrl);
      applySession(next);
      setCapturedImage(dataUrl);
      setConfirmed(false);
    } catch (err) {
      setError(err.message || "Capture failed");
    }
  };

  const onRetake = async () => {
    setCapturedImage(null);
    setConfirmed(false);
    // Stay verified — server still verified; just clear local preview
    setSession((s) =>
      s
        ? {
            ...s,
            status: "verified",
            instruction: "Liveness verified — you may capture a portrait",
          }
        : s
    );
  };

  const onConfirm = async () => {
    if (!sessionIdRef.current) return;
    try {
      const next = await confirmPortrait(sessionIdRef.current);
      applySession(next);
      setConfirmed(true);
    } catch (err) {
      setError(err.message || "Confirm failed");
    }
  };

  const onRetry = async () => {
    if (!sessionIdRef.current) return;
    try {
      const next = await retryChallenge(sessionIdRef.current);
      applySession(next);
      setError(null);
    } catch (err) {
      setError(err.message || "Retry failed");
    }
  };

  const onRestart = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    startSession(undefined);
  };

  const downloadPortrait = () => {
    if (!capturedImage) return;
    const a = document.createElement("a");
    a.href = capturedImage;
    a.download = `verifly-portrait-${Date.now()}.jpg`;
    a.click();
  };

  const status = session?.status;
  const challenges = session?.challenges || [];
  const instruction = error || session?.instruction || "Preparing camera…";
  const secondsLeft = session?.seconds_left ?? 0;
  const lighting =
    session?.quality && session.quality.level !== "ok"
      ? session.quality
      : null;
  const verified = status === "verified";
  const failed = status === "challenge_failed";
  const showLive = !capturedImage;
  const sessionUi = sessionPill(status, error, confirmed);
  const timerActive = status === "challenge_active";
  const timerUrgent = timerActive && secondsLeft <= 3;

  let ovalClass = "lv-oval";
  if (verified) ovalClass += " is-verified";
  else if (status === "challenge_active") ovalClass += " is-active";
  else if (failed) ovalClass += " is-failed";
  else if (session?.face_present) ovalClass += " is-tracking";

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
              sessionUi.tone === "live"
                ? "is-live"
                : sessionUi.tone === "error"
                  ? "is-error"
                  : sessionUi.tone === "done"
                    ? "is-done"
                    : ""
            }`}
          />
          {sessionUi.text}
          {apiReady ? "" : ""}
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
                  Server-authored challenges (YOLO + landmarks). Pass each before
                  the timer ends to unlock capture.
                </p>
              </div>
            </div>

            <ol className="lv-challenges">
              {challenges.map((c) => (
                <li
                  key={`${c.id}-${c.index}`}
                  className={`lv-challenge ${
                    c.state === "active"
                      ? "is-active"
                      : c.state === "passed"
                        ? "is-passed"
                        : c.state === "failed"
                          ? "is-failed"
                          : ""
                  }`}
                >
                  <span className="lv-challenge-index" aria-hidden="true">
                    {c.state === "passed" ? <CheckIcon /> : c.index + 1}
                  </span>
                  <div className="lv-challenge-meta">
                    <span className="lv-challenge-title">{c.title}</span>
                    <span className="lv-challenge-desc">{c.desc}</span>
                  </div>
                  <span
                    className={`lv-badge ${
                      c.state === "active"
                        ? "is-active"
                        : c.state === "passed"
                          ? "is-passed"
                          : c.state === "failed"
                            ? "is-failed"
                            : ""
                    }`}
                  >
                    {statusLabel(c.state)}
                  </span>
                </li>
              ))}
            </ol>

            <div className="lv-hint">
              <strong>Enterprise mode.</strong> Face detection runs on the API
              with YOLO; blink/nod/turn and anti-spoof are scored server-side.
            </div>
          </aside>

          <section className="lv-stage-col">
            {lighting && showLive && (
              <div className={`lv-lighting is-${lighting.level}`} role="status">
                {lighting.message}
              </div>
            )}

            <div className="lv-stage">
              <video
                ref={videoRef}
                className="lv-video-live"
                playsInline
                muted
                autoPlay
                style={{
                  position: "absolute",
                  inset: 0,
                  width: "100%",
                  height: "100%",
                  objectFit: "cover",
                  transform: mirrored ? "scaleX(-1)" : "none",
                }}
              />
              <div className="lv-vignette" aria-hidden="true" />
              {showLive && <div className={ovalClass} aria-hidden="true" />}

              {!showLive && (
                <>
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
                  title={mirrored ? "Mirror on" : "Mirror off"}
                >
                  <MirrorIcon />
                </button>
                <button
                  type="button"
                  className="lv-stage-tool"
                  onClick={onRestart}
                  title="Restart"
                >
                  <RefreshIcon />
                </button>
              </div>

              {loading && (
                <div className="lv-loader">
                  <div className="lv-spinner" />
                  <span>Connecting to liveness API…</span>
                </div>
              )}
            </div>

            <p
              className={`lv-instruction ${error || failed ? "is-error" : ""}`}
              role="status"
              aria-live="polite"
            >
              {!error && !failed && <EyeIcon />}
              {instruction}
            </p>

            <div className="lv-actions">
              {failed && showLive ? (
                <button type="button" className="lv-btn lv-btn-primary" onClick={onRetry}>
                  <RefreshIcon />
                  Retry this challenge
                </button>
              ) : showLive ? (
                <button
                  type="button"
                  className="lv-btn lv-btn-primary"
                  disabled={!verified}
                  onClick={onCapture}
                >
                  <CameraIcon />
                  Capture Portrait
                </button>
              ) : (
                <>
                  <button
                    type="button"
                    className="lv-btn lv-btn-secondary"
                    onClick={onRetake}
                    disabled={confirmed}
                  >
                    <RefreshIcon />
                    Retake
                  </button>
                  {!confirmed ? (
                    <button
                      type="button"
                      className="lv-btn lv-btn-primary"
                      onClick={onConfirm}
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
