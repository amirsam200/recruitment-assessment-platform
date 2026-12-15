"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api-client";

type MonitorStatus = "NO_CAMERA" | "LOADING" | "ACTIVE" | "UNAVAILABLE";
type PresenceState = "PERSON" | "NO_PERSON" | "OBSCURED";

type DetectionCategory = { categoryName?: string; score?: number };
type Detection = { categories?: DetectionCategory[] };
type DetectionResult = { detections?: Detection[] };
type ObjectDetector = {
  detectForVideo: (video: HTMLVideoElement, timestamp: number) => DetectionResult;
  close: () => void;
};
type VisionRuntime = {
  FilesetResolver: {
    forVisionTasks: (wasmPath: string) => Promise<unknown>;
  };
  ObjectDetector: {
    createFromOptions: (
      fileset: unknown,
      options: Record<string, unknown>
    ) => Promise<ObjectDetector>;
  };
};

const VISION_VERSION = "0.10.14";
const VISION_MODULE_URL = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${VISION_VERSION}/vision_bundle.mjs`;
const WASM_URL = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${VISION_VERSION}/wasm`;
const PERSON_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/int8/1/efficientdet_lite0.tflite";
const SAMPLE_INTERVAL_MS = 2000;
const PERSISTENT_SAMPLE_COUNT = 3;
const DARK_FRAME_THRESHOLD = 22;

function meanBrightness(
  video: HTMLVideoElement,
  canvas: HTMLCanvasElement,
  context: CanvasRenderingContext2D
): number | null {
  if (!video.videoWidth || !video.videoHeight) return null;
  canvas.width = 16;
  canvas.height = 12;
  context.drawImage(video, 0, 0, canvas.width, canvas.height);
  const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
  let total = 0;
  for (let index = 0; index < pixels.length; index += 4) {
    total += (pixels[index] + pixels[index + 1] + pixels[index + 2]) / 3;
  }
  return total / (pixels.length / 4);
}

function personConfidence(result: DetectionResult): number | null {
  const scores = (result.detections ?? []).flatMap((detection) =>
    (detection.categories ?? [])
      .filter((category) => category.categoryName?.toLowerCase() === "person")
      .map((category) => category.score ?? 0)
  );
  const confidence = scores.length ? Math.max(...scores) : 0;
  return confidence >= 0.35 ? confidence : null;
}

/**
 * Detects the COCO "person" class locally in the browser. No camera frames are
 * uploaded or persisted. This is a presence signal, not face recognition,
 * identity verification, or proof of misconduct.
 */
export function useCameraPresenceMonitor(
  attemptId: string,
  stream: MediaStream | null
): MonitorStatus {
  const [status, setStatus] = useState<MonitorStatus>("NO_CAMERA");

  useEffect(() => {
    if (!stream || !stream.getVideoTracks().some((track) => track.readyState === "live")) {
      setStatus("NO_CAMERA");
      return;
    }

    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let detector: ObjectDetector | null = null;
    let activeState: PresenceState | null = null;
    let activeSince = 0;
    let candidateState: PresenceState | null = null;
    let candidateSamples = 0;
    let lastVideoTime = -1;

    const video = document.createElement("video");
    video.muted = true;
    video.autoplay = true;
    video.playsInline = true;
    video.srcObject = stream;

    const canvas = document.createElement("canvas");
    const context = canvas.getContext("2d", { willReadFrequently: true });
    if (!context) {
      setStatus("UNAVAILABLE");
      return () => {
        video.pause();
        video.srcObject = null;
      };
    }

    const record = async (
      type: "PERSON_NOT_DETECTED" | "PERSON_DETECTED",
      durationMs?: number,
      metadata?: Record<string, unknown>
    ) => {
      try {
        await api.createEvent(attemptId, type, durationMs, {
          analysis_model: "mediapipe-efficientdet-lite0-person",
          ...metadata,
        });
      } catch {
        // Monitoring is supplemental. A telemetry failure must not stop the exam.
      }
    };

    const analyze = async () => {
      if (cancelled || !detector) return;
      try {
        if (!document.hidden && video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA && video.currentTime !== lastVideoTime) {
          lastVideoTime = video.currentTime;
          const result = detector.detectForVideo(video, performance.now());
          const confidence = personConfidence(result);
          const personDetected = confidence !== null;
          const brightness = meanBrightness(video, canvas, context!);
          const nextState: PresenceState = personDetected
            ? "PERSON"
            : brightness !== null && brightness < DARK_FRAME_THRESHOLD
              ? "OBSCURED"
              : "NO_PERSON";

          if (nextState === candidateState) {
            candidateSamples += 1;
          } else {
            candidateState = nextState;
            candidateSamples = 1;
          }

          if (candidateSamples >= PERSISTENT_SAMPLE_COUNT && nextState !== activeState) {
            if (nextState === "PERSON") {
              if (activeState) {
                void record("PERSON_DETECTED", Date.now() - activeSince, {
                  recovered: true,
                  previous_condition: activeState,
                });
              }
              activeState = null;
              activeSince = 0;
            } else {
              // Keep the latest persistent non-person condition for the eventual
              // recovery event, while preserving the start time of this absence.
              const isFirstAbsenceSignal = activeState === null;
              activeState = nextState;
              if (isFirstAbsenceSignal) {
                activeSince = Date.now();
                void record("PERSON_NOT_DETECTED", undefined, {
                  condition: nextState === "OBSCURED" ? "DARK_OR_OBSCURED" : "NO_PERSON",
                  brightness_mean: brightness === null ? null : Math.round(brightness),
                  person_confidence: confidence === null ? null : Math.round(confidence * 1000) / 1000,
                  detections: result.detections?.length ?? 0,
                  persistence_samples: candidateSamples,
                });
              }
            }
          }
        }
      } catch {
        if (!cancelled) setStatus("UNAVAILABLE");
      }
      if (!cancelled) timer = setTimeout(() => void analyze(), SAMPLE_INTERVAL_MS);
    };

    const initialize = async () => {
      setStatus("LOADING");
      try {
        await video.play();
        // Keep the model outside the Next.js bundle. The model and WASM are
        // fetched by the candidate browser; inference runs on the local device.
        const runtime = await import(/* webpackIgnore: true */ VISION_MODULE_URL) as unknown as VisionRuntime;
        const fileset = await runtime.FilesetResolver.forVisionTasks(WASM_URL);
        const options = {
          runningMode: "VIDEO",
          scoreThreshold: 0.35,
          maxResults: 5,
          categoryAllowlist: ["person"],
        };
        let created: ObjectDetector;
        try {
          created = await runtime.ObjectDetector.createFromOptions(fileset, {
            ...options,
            baseOptions: { modelAssetPath: PERSON_MODEL_URL, delegate: "GPU" },
          });
        } catch {
          // Some managed devices disable WebGL. Fall back to CPU rather than
          // making camera-presence monitoring unavailable immediately.
          created = await runtime.ObjectDetector.createFromOptions(fileset, {
            ...options,
            baseOptions: { modelAssetPath: PERSON_MODEL_URL, delegate: "CPU" },
          });
        }
        if (cancelled) {
          created.close();
          return;
        }
        detector = created;
        setStatus("ACTIVE");
        void analyze();
      } catch {
        if (!cancelled) setStatus("UNAVAILABLE");
      }
    };

    void initialize();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
      detector?.close();
      video.pause();
      video.srcObject = null;
      // Do not emit PERSON_DETECTED on shutdown: stopping the page/camera is
      // not evidence that a person returned to the frame.
    };
  }, [attemptId, stream]);

  return status;
}
