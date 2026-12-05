import { useCallback, useEffect, useRef, useState } from "react";
import {
  Alert,
  Avatar,
  Button,
  Card,
  Layout,
  Space,
  Spin,
  Steps,
  Tag,
  Typography,
} from "antd";
import {
  CameraOutlined,
  CheckCircleFilled,
  DownloadOutlined,
  EyeOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  SwapOutlined,
} from "@ant-design/icons";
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

function sessionPill(status, error, confirmed) {
  if (error) return { text: "Session error", tone: "error" };
  if (confirmed) return { text: "Confirmed", tone: "done" };
  if (status === "captured") return { text: "Portrait captured", tone: "done" };
  if (status === "verified") return { text: "Ready to capture", tone: "done" };
  if (status === "challenge_failed") return { text: "Challenge failed", tone: "error" };
  if (status === "expired") return { text: "Liveness paused", tone: "error" };
  if (!status || status === "created") return { text: "Preparing", tone: "" };
  return { text: "Live Session", tone: "live" };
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

export default function LivenessVerification({
  initialSession = null,
  caseReference = "",
  customerName = "",
  assistedBy = "",
  onExit,
  onComplete,
}) {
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

  useEffect(() => {
    mirroredRef.current = mirrored;
  }, [mirrored]);

  const applySession = useCallback((data) => {
    setSession(data);
    sessionIdRef.current = data.session_id;
  }, []);

  const startSession = useCallback(async (signal) => {
    try {
      await getHealth();
      if (signal?.aborted) return;
      const data = initialSession || (await createSession());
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
  }, [applySession, initialSession]);

  useEffect(() => {
    const controller = new AbortController();
    const video = videoRef.current;
    const startupTimer = window.setTimeout(() => {
      void startSession(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(startupTimer);
      controller.abort();
      streamRef.current?.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
      window.speechSynthesis?.cancel();
      if (video) video.srcObject = null;
    };
  }, [startSession]);

  // Server-authoritative frame loop
  useEffect(() => {
    if (
      loading ||
      error ||
      capturedImage ||
      session?.status === "verified" ||
      session?.status === "captured" ||
      session?.status === "confirmed" ||
      session?.status === "challenge_failed" ||
      session?.status === "expired" ||
      !sessionIdRef.current
    ) {
      return undefined;
    }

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
    if (onExit) {
      onExit();
      return;
    }
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setLoading(true);
    setError(null);
    setCapturedImage(null);
    setConfirmed(false);
    startSession(undefined);
  };

  const downloadPortrait = () => {
    if (!capturedImage) return;
    const a = document.createElement("a");
    a.href = capturedImage;
    a.download = `verifly-portrait-${Date.now()}.jpg`;
    a.click();
  };

  const speakInstruction = () => {
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(instruction);
    utterance.rate = 0.85;
    window.speechSynthesis.speak(utterance);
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
  const activeChallengeIndex = challenges.findIndex(
    (challenge) => challenge.state === "active" || challenge.state === "failed"
  );

  let ovalClass = "lv-oval";
  if (verified) ovalClass += " is-verified";
  else if (status === "challenge_active") ovalClass += " is-active";
  else if (failed) ovalClass += " is-failed";
  else if (session?.face_present) ovalClass += " is-tracking";

  return (
    <Layout className={`lv ${initialSession ? "lv-senior" : ""}`}>
      <Layout.Header className="lv-header">
        <div className="lv-brand-row">
          <Typography.Text className="lv-logo" strong>verifly</Typography.Text>
          <span className="lv-brand-divider" aria-hidden="true" />
          <Typography.Text className="lv-brand-label" type="secondary">
            {initialSession ? "Senior Citizen KYC" : "Live access check"}
          </Typography.Text>
        </div>
        <Tag
          color={
            sessionUi.tone === "error"
              ? "error"
              : sessionUi.tone === "done"
                ? "success"
                : sessionUi.tone === "live"
                  ? "processing"
                  : "default"
          }
          role="status"
        >
          {sessionUi.text}
        </Tag>
      </Layout.Header>

      <Layout.Content className="lv-main">
        <Card className="lv-card" size="small">
          <aside className="lv-rail">
            <div className="lv-rail-intro">
              <Avatar
                className="lv-shield"
                shape="square"
                icon={<SafetyCertificateOutlined />}
              />
              <div>
                <Typography.Title level={5}>
                  {customerName ? `Liveness for ${customerName}` : "Complete all challenges"}
                </Typography.Title>
                <Typography.Paragraph type="secondary">
                  {caseReference ? `KYC reference: ${caseReference}. ` : ""}
                  {assistedBy ? `${assistedBy} is assisting. ` : ""}
                  You have up to 20 seconds for each instruction. Ask an
                  assistant to help position the camera if needed.
                </Typography.Paragraph>
              </div>
            </div>

            <Steps
              className="lv-challenges"
              direction="vertical"
              size="small"
              current={Math.max(activeChallengeIndex, 0)}
              items={challenges.map((challenge) => ({
                title: challenge.title,
                description: challenge.desc,
                status:
                  challenge.state === "passed"
                    ? "finish"
                    : challenge.state === "failed"
                      ? "error"
                      : challenge.state === "active"
                        ? "process"
                        : "wait",
              }))}
            />

            <Alert
              className="lv-hint"
              type="info"
              showIcon
              title="Liveness verification"
              description="Face detection, gestures, and anti-spoof checks are evaluated by the API."
            />
          </aside>

          <section className="lv-stage-col">
            {lighting && showLive && (
              <Alert
                className={`lv-lighting is-${lighting.level}`}
                type={lighting.level === "dark" ? "warning" : "info"}
                showIcon
                banner
                title={lighting.message}
              />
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
                  <Tag className="lv-captured-badge" color="success">Captured</Tag>
                </>
              )}

              {timerActive && (
                <Tag className={`lv-timer ${timerUrgent ? "is-urgent" : ""}`} color={timerUrgent ? "error" : "default"} aria-live="polite">
                  {secondsLeft}s
                </Tag>
              )}

              <Space className="lv-stage-tools" size="small">
                <Button
                  type={mirrored ? "primary" : "default"}
                  size="small"
                  shape="circle"
                  className="lv-stage-tool"
                  icon={<SwapOutlined />}
                  onClick={() => setMirrored((v) => !v)}
                  aria-pressed={mirrored}
                  title={mirrored ? "Mirror on" : "Mirror off"}
                />
                <Button
                  className="lv-stage-tool"
                  size="small"
                  shape="circle"
                  icon={<ReloadOutlined />}
                  onClick={onRestart}
                  title={onExit ? "Return to KYC" : "Restart session"}
                  aria-label={onExit ? "Return to KYC" : "Restart session"}
                />
              </Space>

              {loading && (
                <div className="lv-loader">
                  <Spin description="Connecting to liveness API…" />
                </div>
              )}
            </div>

            <Typography.Paragraph
              className={`lv-instruction ${error || failed ? "is-error" : ""}`}
              role="status"
              aria-live="polite"
            >
              {!error && !failed && <EyeOutlined />}
              {instruction}
            </Typography.Paragraph>
            <Button
              className="lv-speak"
              onClick={speakInstruction}
              disabled={!("speechSynthesis" in window)}
            >
              Read instruction aloud
            </Button>

            <div className="lv-actions">
              {failed && showLive ? (
                <Button type="primary" icon={<ReloadOutlined />} onClick={onRetry}>
                  Retry this challenge
                </Button>
              ) : showLive ? (
                <Button
                  type="primary"
                  icon={<CameraOutlined />}
                  disabled={!verified}
                  onClick={onCapture}
                >
                  Capture Portrait
                </Button>
              ) : (
                <>
                  <Button
                    icon={<ReloadOutlined />}
                    onClick={onRetake}
                    disabled={confirmed}
                  >
                    Retake
                  </Button>
                  {!confirmed ? (
                    <Button
                      type="primary"
                      icon={<CheckCircleFilled />}
                      onClick={onConfirm}
                    >
                      Confirm
                    </Button>
                  ) : (
                    <>
                      <Button
                        icon={<DownloadOutlined />}
                        onClick={downloadPortrait}
                      >
                        Download portrait
                      </Button>
                      {onComplete && (
                        <Button
                          type="primary"
                          onClick={onComplete}
                        >
                          Continue to KYC result
                        </Button>
                      )}
                    </>
                  )}
                </>
              )}
            </div>
          </section>
        </Card>
      </Layout.Content>
    </Layout>
  );
}
