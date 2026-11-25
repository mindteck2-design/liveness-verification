import { useEffect, useRef, useState } from "react";
import { FaceLandmarker, FilesetResolver } from "@mediapipe/tasks-vision";

/**
 * Loads MediaPipe FaceLandmarker + user camera.
 * Keeps video/canvas refs mounted by the caller.
 */
export function useFaceLandmarker({ videoRef, enabled = true }) {
  const landmarkerRef = useRef(null);
  const streamRef = useRef(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!enabled) return undefined;

    let cancelled = false;

    const init = async () => {
      try {
        setLoading(true);
        setError(null);

        const vision = await FilesetResolver.forVisionTasks("/wasm");
        if (cancelled) return;

        landmarkerRef.current = await FaceLandmarker.createFromOptions(vision, {
          baseOptions: {
            modelAssetPath: "/models/face_landmarker.task",
          },
          runningMode: "VIDEO",
          numFaces: 1,
        });

        if (cancelled) return;

        const stream = await navigator.mediaDevices.getUserMedia({
          video: {
            width: 720,
            height: 1280,
            facingMode: "user",
            aspectRatio: 9 / 16,
          },
          audio: false,
        });

        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }

        streamRef.current = stream;
        const video = videoRef.current;
        if (!video) {
          stream.getTracks().forEach((t) => t.stop());
          throw new Error("Video element not mounted");
        }

        video.srcObject = stream;
        await video.play();

        if (cancelled) return;
        setReady(true);
        setLoading(false);
      } catch (err) {
        console.error(err);
        if (!cancelled) {
          setError(err);
          setLoading(false);
          setReady(false);
        }
      }
    };

    init();

    return () => {
      cancelled = true;
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
      if (videoRef.current) {
        videoRef.current.srcObject = null;
      }
      landmarkerRef.current?.close?.();
      landmarkerRef.current = null;
      setReady(false);
    };
  }, [enabled, videoRef]);

  return { landmarkerRef, ready, loading, error };
}
