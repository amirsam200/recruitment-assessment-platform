"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api-client";
import { pickMimeType } from "@/lib/browser";
import type { EventType, RecordingType } from "@/types/api";

type StreamPair = { camera: MediaStream; screen: MediaStream };

type RecorderState = {
  cameraId: string | null;
  screenId: string | null;
  cameraActive: boolean;
  screenActive: boolean;
};

export function useAttemptRecorder(attemptId: string, enabled: boolean, initialStreams?: StreamPair | null) {
  const [state, setState] = useState<RecorderState>({ cameraId: null, screenId: null, cameraActive: false, screenActive: false });
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const recorders = useRef<Record<RecordingType, MediaRecorder | null>>({ CAMERA: null, SCREEN: null });
  const streams = useRef<StreamPair | null>(null);
  const ids = useRef<Record<RecordingType, string | null>>({ CAMERA: null, SCREEN: null });
  const queues = useRef<Record<RecordingType, Blob[]>>({ CAMERA: [], SCREEN: [] });
  const uploading = useRef<Record<RecordingType, boolean>>({ CAMERA: false, SCREEN: false });
  const interruptionStarted = useRef<Record<RecordingType, number | null>>({ CAMERA: null, SCREEN: null });

  const flush = useCallback(async (type: RecordingType) => {
    if (uploading.current[type] || !ids.current[type]) return;
    uploading.current[type] = true;
    try {
      while (queues.current[type].length && ids.current[type]) {
        const blob = queues.current[type][0];
        await api.uploadRecordingChunk(ids.current[type]!, blob);
        queues.current[type].shift();
      }
    } catch {
      setError(`${type === "CAMERA" ? "دوربین" : "صفحه‌نمایش"}: آپلود موقتاً ناموفق بود. اتصال را بررسی کنید.`);
      setTimeout(() => void flush(type), 3000);
    } finally {
      uploading.current[type] = false;
    }
  }, []);

  const logEvent = useCallback(async (type: EventType, durationMs?: number) => {
    try {
      await api.createEvent(attemptId, type, durationMs);
    } catch {
      // Event logging is secondary to answer persistence. Keep the exam usable.
    }
  }, [attemptId]);

  const startOne = useCallback(async (type: RecordingType, stream: MediaStream) => {
    const started = await api.startRecording(attemptId, type);
    ids.current[type] = started.recording_id;

    const mimeType = pickMimeType();
    const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    recorders.current[type] = recorder;

    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) {
        queues.current[type].push(event.data);
        void flush(type);
      }
    };
    recorder.onerror = () => setError(`${type === "CAMERA" ? "دوربین" : "صفحه‌نمایش"}: خطا در ضبط.`);
    recorder.start(10000);
    setState((old) => ({ ...old, [`${type === "CAMERA" ? "camera" : "screen"}Id`]: started.recording_id, [`${type === "CAMERA" ? "camera" : "screen"}Active`]: true } as RecorderState));
  }, [attemptId, flush]);

  const stopOne = useCallback(async (type: RecordingType, complete: boolean) => {
    const recorder = recorders.current[type];
    if (recorder && recorder.state !== "inactive") {
      await new Promise<void>((resolve) => {
        const previous = recorder.onstop;
        recorder.onstop = () => { previous?.call(recorder, new Event("stop")); resolve(); };
        recorder.stop();
      });
    }
    await flush(type);
    if (complete && ids.current[type]) {
      try { await api.completeRecording(ids.current[type]!); } catch { setError(`${type}: پایان ضبط ثبت نشد.`); }
    }
    setState((old) => ({ ...old, [`${type === "CAMERA" ? "camera" : "screen"}Active`]: false } as RecorderState));
  }, [flush]);

  const acquire = useCallback(async (): Promise<StreamPair> => {
    const camera = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
    try {
      const screen = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
      return { camera, screen };
    } catch (error) {
      camera.getTracks().forEach((track) => track.stop());
      throw error;
    }
  }, []);

  const startWithStreams = useCallback(async (pair: StreamPair) => {
    setError("");
    streams.current = pair;
    await startOne("CAMERA", pair.camera);
    await startOne("SCREEN", pair.screen);

    const screenTrack = pair.screen.getVideoTracks()[0];
    const cameraTrack = pair.camera.getVideoTracks()[0];

    screenTrack?.addEventListener("ended", () => {
      interruptionStarted.current.SCREEN = Date.now();
      setNotice("اشتراک‌گذاری صفحه متوقف شد. حداکثر ۱۲۰ ثانیه برای بازگشت فرصت دارید.");
      void logEvent("SCREEN_INTERRUPTED");
      setState((old) => ({ ...old, screenActive: false }));
    });
    cameraTrack?.addEventListener("ended", () => {
      interruptionStarted.current.CAMERA = Date.now();
      setNotice("دوربین متوقف شد. حداکثر ۱۲۰ ثانیه برای بازگشت فرصت دارید.");
      void logEvent("CAMERA_INTERRUPTED");
      setState((old) => ({ ...old, cameraActive: false }));
    });
  }, [logEvent, startOne]);

  const startFromUserGesture = useCallback(async () => {
    const pair = await acquire();
    await startWithStreams(pair);
  }, [acquire, startWithStreams]);

  const resume = useCallback(async (type: RecordingType) => {
    try {
      const newStream = type === "SCREEN"
        ? await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false })
        : await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      if (type === "SCREEN") streams.current = { camera: streams.current?.camera ?? newStream, screen: newStream };
      else streams.current = { camera: newStream, screen: streams.current?.screen ?? newStream };
      const startedAt = interruptionStarted.current[type];
      const durationMs = startedAt ? Date.now() - startedAt : undefined;
      interruptionStarted.current[type] = null;
      setNotice("");
      await startOne(type, newStream);
      await logEvent("RECORDING_RESUMED", durationMs);
      const track = newStream.getVideoTracks()[0];
      track?.addEventListener("ended", () => {
        interruptionStarted.current[type] = Date.now();
        setNotice(`${type === "SCREEN" ? "اشتراک‌گذاری صفحه" : "دوربین"} متوقف شد. حداکثر ۱۲۰ ثانیه برای بازگشت فرصت دارید.`);
        void logEvent(type === "SCREEN" ? "SCREEN_INTERRUPTED" : "CAMERA_INTERRUPTED");
        setState((old) => ({ ...old, [`${type === "SCREEN" ? "screen" : "camera"}Active`]: false } as RecorderState));
      });
    } catch {
      setError(`بازگشت ${type === "SCREEN" ? "صفحه‌نمایش" : "دوربین"} انجام نشد.`);
    }
  }, [logEvent, startOne]);

  useEffect(() => {
    if (!enabled || !initialStreams) return;
    void startWithStreams(initialStreams).catch(() => setError("فعال‌سازی ضبط انجام نشد. لطفاً مجوزهای مرورگر را بررسی کنید."));
  }, [enabled, initialStreams, startWithStreams]);

  useEffect(() => {
    return () => {
      for (const type of ["CAMERA", "SCREEN"] as RecordingType[]) {
        const recorder = recorders.current[type];
        if (recorder && recorder.state !== "inactive") recorder.stop();
      }
      streams.current?.camera.getTracks().forEach((track) => track.stop());
      streams.current?.screen.getTracks().forEach((track) => track.stop());
    };
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => {
      for (const type of ["CAMERA", "SCREEN"] as RecordingType[]) {
        const startedAt = interruptionStarted.current[type];
        if (startedAt && Date.now() - startedAt >= 120000) {
          interruptionStarted.current[type] = null;
          void logEvent(type === "SCREEN" ? "SCREEN_INTERRUPTED" : "CAMERA_INTERRUPTED", Date.now() - startedAt);
          setError(`${type === "SCREEN" ? "ضبط صفحه‌نمایش" : "ضبط دوربین"} بیش از ۱۲۰ ثانیه قطع بوده است. آزمون در وضعیت Interrupted قرار می‌گیرد.`);
        }
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [logEvent]);

  const stopAndCompleteAll = useCallback(async () => {
    await stopOne("SCREEN", true);
    await stopOne("CAMERA", true);
    streams.current?.camera.getTracks().forEach((track) => track.stop());
    streams.current?.screen.getTracks().forEach((track) => track.stop());
  }, [stopOne]);

  return { state, notice, error, startFromUserGesture, resume, stopAndCompleteAll };
}
