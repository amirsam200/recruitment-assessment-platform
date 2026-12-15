"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api-client";
import {
  classifyFrameQuality,
  classifyTemporalChange,
  isPosePresent,
  isSpatiallyLowQuality,
  measureFrameQuality,
  measureSpatialFrameQuality,
  measureTemporalDifference,
  nextSampleInterval,
  summarizeSpatialQuality,
  PERSISTENT_SAMPLE_COUNT,
  type PresenceCandidate,
} from "./cameraPresenceLogic";

type MonitorStatus = "NO_CAMERA" | "LOADING" | "ACTIVE" | "UNAVAILABLE";
type PresenceState = "PERSON" | "NO_PERSON" | "LOW_IMAGE_QUALITY";
type DetectionCategory = { categoryName?: string; score?: number };
type Detection = { categories?: DetectionCategory[] };
type DetectionResult = { detections?: Detection[] };
type PoseResult = { landmarks?: Array<Array<{ visibility?: number; presence?: number }>> };
type ObjectDetector = {
  detectForVideo: (video: HTMLVideoElement, timestamp: number) => DetectionResult;
  close: () => void;
};
type PoseLandmarker = {
  detectForVideo: (video: HTMLVideoElement, timestamp: number) => PoseResult;
  close: () => void;
};
type VisionRuntime = {
  FilesetResolver: { forVisionTasks: (wasmPath: string) => Promise<unknown> };
  ObjectDetector: {
    createFromOptions: (fileset: unknown, options: Record<string, unknown>) => Promise<ObjectDetector>;
  };
  PoseLandmarker: {
    createFromOptions: (fileset: unknown, options: Record<string, unknown>) => Promise<PoseLandmarker>;
  };
};

const VISION_VERSION = "0.10.14";
const VISION_MODULE_URL = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${VISION_VERSION}/vision_bundle.mjs`;
const WASM_URL = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${VISION_VERSION}/wasm`;
const PERSON_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/int8/1/efficientdet_lite0.tflite";
const POSE_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task";

function readFrameSnapshot(
  video: HTMLVideoElement,
  canvas: HTMLCanvasElement,
  context: CanvasRenderingContext2D,
  previousPixels: Uint8ClampedArray | null
) {
  if (!video.videoWidth || !video.videoHeight) return null;
  canvas.width = 32;
  canvas.height = 24;
  context.drawImage(video, 0, 0, canvas.width, canvas.height);
  const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
  const spatial = measureSpatialFrameQuality(pixels, canvas.width, canvas.height);
  const temporal = previousPixels
    ? measureTemporalDifference(pixels, previousPixels, canvas.width, canvas.height)
    : null;
  return {
    pixels: new Uint8ClampedArray(pixels),
    metrics: measureFrameQuality(pixels, canvas.width, canvas.height),
    spatial,
    spatialDistribution: summarizeSpatialQuality(spatial),
    temporal,
    temporalChange: classifyTemporalChange(temporal),
  };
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
 * All inference stays in the candidate browser. No frames are uploaded or
 * persisted. This is a coarse presence/quality signal, never identity proof.
 */
export function useCameraPresenceMonitor(
  attemptId: string,
  stream: MediaStream | null
): MonitorStatus {
  const [status, setStatus] = useState<MonitorStatus>("NO_CAMERA");
  const presenceRef = useRef<{
    attemptId: string;
    activeState: PresenceState | null;
    activeSince: number;
    suspendedAt: number | null;
  }>({ attemptId, activeState: null, activeSince: 0, suspendedAt: null });

  useEffect(() => {
    if (presenceRef.current.attemptId !== attemptId) {
      presenceRef.current = { attemptId, activeState: null, activeSince: 0, suspendedAt: null };
    }
    if (!stream || !stream.getVideoTracks().some((track) => track.readyState === "live")) {
      setStatus("NO_CAMERA");
      return;
    }

    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let detector: ObjectDetector | null = null;
    let poseLandmarker: PoseLandmarker | null = null;
    let poseReady = false;
    let poseLoading = false;
    let runtimeRef: VisionRuntime | null = null;
    let filesetRef: unknown = null;
    const presence = presenceRef.current;
    if (presence.suspendedAt !== null) {
      presence.activeSince += Date.now() - presence.suspendedAt;
      presence.suspendedAt = null;
    }
    let candidateState: PresenceCandidate | null = null;
    let candidateSamples = 0;
    let consecutivePrimaryMisses = 0;
    let lastVideoTime = -1;
    let previousFramePixels: Uint8ClampedArray | null = null;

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
          analysis_model: "mediapipe-efficientdet-lite0+pose-landmarker-lite",
          ...metadata,
        });
      } catch {
        // Telemetry is supplemental and must never block the exam.
      }
    };

    const initializePoseFallback = async (
      runtime: VisionRuntime,
      fileset: unknown
    ) => {
      poseLoading = true;
      try {
        // Pose Landmarker Lite is loaded only after the primary detector misses.
        // It is used only when the object detector misses, limiting extra CPU work.
        const created = await runtime.PoseLandmarker.createFromOptions(fileset, {
          baseOptions: { modelAssetPath: POSE_MODEL_URL, delegate: "CPU" },
          runningMode: "VIDEO",
          numPoses: 2,
          minPoseDetectionConfidence: 0.35,
          minPosePresenceConfidence: 0.35,
          minTrackingConfidence: 0.35,
        });
        if (cancelled) {
          created.close();
          return;
        }
        poseLandmarker = created;
      } catch {
        poseLandmarker = null;
      } finally {
        poseReady = true;
        poseLoading = false;
      }
    };

    const analyze = async () => {
      if (cancelled || !detector) return;
      try {
        if (!document.hidden && video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA && video.currentTime !== lastVideoTime) {
          lastVideoTime = video.currentTime;
          const result = detector.detectForVideo(video, performance.now());
          const confidence = personConfidence(result);
          let personDetected = confidence !== null;
          let detectionSource = personDetected ? "OBJECT_DETECTOR" : "NONE";
          if (personDetected) {
            consecutivePrimaryMisses = 0;
          } else {
            consecutivePrimaryMisses += 1;
            if (runtimeRef && filesetRef && !poseReady && !poseLoading) {
              void initializePoseFallback(runtimeRef, filesetRef);
            }
            if (consecutivePrimaryMisses >= 1 && poseLandmarker) {
              try {
                const poseResult = poseLandmarker.detectForVideo(video, performance.now());
                personDetected = isPosePresent(poseResult.landmarks ?? []);
                if (personDetected) detectionSource = "POSE_LANDMARKER";
              } catch {
                // A fallback-model failure must not interrupt the primary detector.
              }
            }
          }

          const snapshot = readFrameSnapshot(video, canvas, context, previousFramePixels);
          if (snapshot) previousFramePixels = snapshot.pixels;
          const metrics = snapshot?.metrics ?? null;
          const quality = classifyFrameQuality(metrics);
          const spatialDistribution = snapshot?.spatialDistribution ?? null;
          // A broad low-information distribution is an image-quality warning,
          // not proof that the camera lens is covered. Localized regions are
          // retained as telemetry without changing the presence classification.
          const spatiallyLowQualityRatio = spatialDistribution
            ? spatialDistribution.darkTileRatio + spatialDistribution.lowInformationTileRatio
            : null;
          const spatialQualityWarning = isSpatiallyLowQuality(spatialDistribution);
          // Do not declare absence until the fallback model has either loaded
          // or failed. This avoids a false event during its initial download.
          const fallbackPending = !personDetected && !poseReady;
          if (quality === "UNAVAILABLE") { candidateState = null; candidateSamples = 0; }
          if (quality !== "UNAVAILABLE" && !fallbackPending) {
            const nextState: PresenceCandidate = personDetected
              ? "PERSON"
              : quality === "DARK" || quality === "LOW_VISUAL_INFORMATION" || spatialQualityWarning
                ? "LOW_IMAGE_QUALITY"
                : "NO_PERSON";

            if (nextState === candidateState) candidateSamples += 1;
            else {
              candidateState = nextState;
              candidateSamples = 1;
            }

            if (candidateSamples >= PERSISTENT_SAMPLE_COUNT) {
              if (nextState !== presence.activeState) {
                if (nextState === "PERSON") {
                  if (presence.activeState) {
                    void record("PERSON_DETECTED", Date.now() - presence.activeSince, {
                      recovered: true,
                      previous_condition: presence.activeState,
                      recovery_model: detectionSource,
                      person_confidence: confidence,
                    });
                  }
                  presence.activeState = null;
                  presence.activeSince = 0;
                } else {
                  const isFirstAbsenceSignal = presence.activeState === null;
                  presence.activeState = nextState;
                  if (isFirstAbsenceSignal) {
                    presence.activeSince = Date.now();
                    void record("PERSON_NOT_DETECTED", undefined, {
                      condition: nextState === "LOW_IMAGE_QUALITY" ? "IMAGE_QUALITY_WARNING" : "NO_PERSON",
                      // Global and spatial quality are separate signals and may disagree.
                      image_quality: quality,
                      spatial_quality: spatialDistribution
                        ? spatialQualityWarning ? "LOW_INFORMATION_DISTRIBUTION" : "MIXED_OR_NORMAL_DISTRIBUTION"
                        : "UNAVAILABLE",
                      spatial_quality_warning: spatialQualityWarning,
                      spatial_low_quality_ratio: spatiallyLowQualityRatio === null
                        ? null
                        : Math.round(spatiallyLowQualityRatio * 1000) / 1000,
                      brightness_mean: metrics ? Math.round(metrics.brightnessMean) : null,
                      luminance_variance: metrics ? Math.round(metrics.luminanceVariance * 100) / 100 : null,
                      edge_density: metrics ? Math.round(metrics.edgeDensity * 1000) / 1000 : null,
                      spatial_dark_tile_ratio: spatialDistribution ? Math.round(spatialDistribution.darkTileRatio * 1000) / 1000 : null,
                      spatial_low_information_tile_ratio: spatialDistribution ? Math.round(spatialDistribution.lowInformationTileRatio * 1000) / 1000 : null,
                      spatial_normal_tile_ratio: spatialDistribution ? Math.round(spatialDistribution.normalTileRatio * 1000) / 1000 : null,
                      temporal_change: snapshot?.temporalChange ?? "INSUFFICIENT_DATA",
                      temporal_mean_absolute_difference: snapshot?.temporal ? Math.round(snapshot.temporal.meanAbsoluteDifference * 100) / 100 : null,
                      temporal_changed_pixel_ratio: snapshot?.temporal ? Math.round(snapshot.temporal.changedPixelRatio * 1000) / 1000 : null,
                      temporal_changed_tile_ratio: snapshot?.temporal ? Math.round(snapshot.temporal.changedTileRatio * 1000) / 1000 : null,
                      person_confidence: confidence,
                      detections: result.detections?.length ?? 0,
                      persistence_samples: candidateSamples,
                      fallback_checked: poseReady,
                      fallback_person_detected: detectionSource === "POSE_LANDMARKER",
                    });
                  }
                }
              }
              candidateSamples = 0;
            }
          }
        }
      } catch {
        if (!cancelled) setStatus("UNAVAILABLE");
      }
      if (!cancelled) {
        timer = setTimeout(
          () => void analyze(),
          nextSampleInterval(candidateSamples)
        );
      }
    };

    const initialize = async () => {
      setStatus("LOADING");
      try {
        await video.play();
        const runtime = await import(/* webpackIgnore: true */ VISION_MODULE_URL) as unknown as VisionRuntime;
        const fileset = await runtime.FilesetResolver.forVisionTasks(WASM_URL);
        runtimeRef = runtime;
        filesetRef = fileset;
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

    const handleVisibilityChange = () => {
      if (document.hidden) {
        if (timer) clearTimeout(timer);
        timer = null;
        return;
      }
      // Do not let stale pre-background samples confirm a transition.
      candidateState = null;
      candidateSamples = 0;
      previousFramePixels = null;
      lastVideoTime = -1;
      if (timer) clearTimeout(timer);
      timer = null;
      void analyze();
    };
    document.addEventListener("visibilitychange", handleVisibilityChange);

    void initialize();
    return () => {
      cancelled = true;
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      if (timer) clearTimeout(timer);
      detector?.close();
      poseLandmarker?.close();
      video.pause();
      video.srcObject = null;
      if (presence.activeState !== null && presence.suspendedAt === null) {
        presence.suspendedAt = Date.now();
      }
    };
  }, [attemptId, stream]);

  return status;
}
