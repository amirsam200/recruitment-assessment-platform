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

type RecordingSession = {
  id: string;
  recorder: MediaRecorder;
  queue: Blob[];
  stopped: Promise<void>;
  uploading: Promise<void> | null;
  finishing: Promise<void> | null;
};

export function useAttemptRecorder(attemptId: string, enabled: boolean, initialStreams?: StreamPair | null) {
  const [state, setState] = useState<RecorderState>({ cameraId: null, screenId: null, cameraActive: false, screenActive: false });
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const sessions = useRef<Record<RecordingType, RecordingSession | null>>({ CAMERA: null, SCREEN: null });
  const finishing = useRef<Record<RecordingType, Set<Promise<void>>>>({ CAMERA: new Set(), SCREEN: new Set() });
  const streams = useRef<StreamPair | null>(null);
  const interruptionStarted = useRef<Record<RecordingType, number | null>>({ CAMERA: null, SCREEN: null });

  const flushSession = useCallback(async (type: RecordingType, session: RecordingSession): Promise<void> => {
    if (session.uploading) {
      await session.uploading;
    }
    if (session.queue.length === 0) return;

    const uploadTask = (async () => {
      while (session.queue.length > 0) {
        const blob = session.queue[0];
        await api.uploadRecordingChunk(session.id, blob);
        session.queue.shift();
      }
    })();
    session.uploading = uploadTask;
    try {
      await uploadTask;
    } catch (uploadError) {
      setError(`${type === "CAMERA" ? "دوربین" : "صفحه‌نمایش"}: آپلود موقتاً ناموفق بود. اتصال را بررسی کنید.`);
      throw uploadError;
    } finally {
      session.uploading = null;
    }

    // A dataavailable event may enqueue another final chunk while an earlier
    // upload is finishing. Drain until the queue is truly empty.
    if (session.queue.length > 0) await flushSession(type, session);
  }, []);

  const logEvent = useCallback(async (type: EventType, durationMs?: number) => {
    try {
      await api.createEvent(attemptId, type, durationMs);
    } catch {
      // Event logging is secondary to answer persistence. Keep the exam usable.
    }
  }, [attemptId]);

  const finishSession = useCallback((type: RecordingType, session: RecordingSession): Promise<void> => {
    if (session.finishing) return session.finishing;

    const task = (async () => {
      if (session.recorder.state !== "inactive") session.recorder.stop();
      // The stop event follows the final dataavailable event. Wait for it
      // before draining the upload queue and closing this exact segment.
      await session.stopped;
      await flushSession(type, session);
      await api.completeRecording(session.id);
    })();
    session.finishing = task;
    finishing.current[type].add(task);
    if (sessions.current[type] === session) sessions.current[type] = null;

    void task.finally(() => {
      finishing.current[type].delete(task);
    }).catch(() => {
      setError(`${type === "CAMERA" ? "دوربین" : "صفحه‌نمایش"}: تکمیل این بخش از ضبط انجام نشد؛ وضعیت آن در پنل HR قابل بررسی است.`);
    });

    return task;
  }, [flushSession]);

  const stopOne = useCallback(async (type: RecordingType, complete: boolean) => {
    const session = sessions.current[type];
    if (session && complete) {
      await finishSession(type, session);
    } else if (session) {
      if (session.recorder.state !== "inactive") session.recorder.stop();
    }
    if (complete) {
      // A type can have multiple segments finalizing at once after a quick
      // stop/resume cycle. Wait for every in-flight segment, not just the latest.
      await Promise.all([...finishing.current[type]]);
    }
    setState((old) => ({ ...old, [`${type === "CAMERA" ? "camera" : "screen"}Active`]: false } as RecorderState));
  }, [finishSession]);

  const startOne = useCallback(async (type: RecordingType, stream: MediaStream) => {
    const started = await api.startRecording(attemptId, type);
    const mimeType = pickMimeType();
    const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    let resolveStopped!: () => void;
    const stopped = new Promise<void>((resolve) => { resolveStopped = resolve; });
    const session: RecordingSession = {
      id: started.recording_id,
      recorder,
      queue: [],
      stopped,
      uploading: null,
      finishing: null,
    };
    sessions.current[type] = session;

    recorder.addEventListener("dataavailable", (event) => {
      if (event.data.size > 0) {
        session.queue.push(event.data);
        void flushSession(type, session).catch(() => {
          // The queued chunk remains available for the next flush attempt.
        });
      }
    });
    recorder.addEventListener("stop", resolveStopped, { once: true });
    recorder.addEventListener("error", () => setError(`${type === "CAMERA" ? "دوربین" : "صفحه‌نمایش"}: خطا در ضبط.`), { once: true });
    recorder.start(10000);

    setState((old) => ({
      ...old,
      [`${type === "CAMERA" ? "camera" : "screen"}Id`]: started.recording_id,
      [`${type === "CAMERA" ? "camera" : "screen"}Active`]: true,
    } as RecorderState));

    const track = stream.getVideoTracks()[0];
    track?.addEventListener("ended", () => {
      interruptionStarted.current[type] = Date.now();
      setNotice(`${type === "SCREEN" ? "اشتراک‌گذاری صفحه" : "دوربین"} متوقف شد. حداکثر ۱۲۰ ثانیه برای بازگشت فرصت دارید.`);
      void logEvent(type === "SCREEN" ? "SCREEN_INTERRUPTED" : "CAMERA_INTERRUPTED");
      setState((old) => ({ ...old, [`${type === "SCREEN" ? "screen" : "camera"}Active`]: false }));
      // Every interruption closes its own segment. A later resume creates a
      // new session and cannot overwrite the previous segment's recording ID.
      void finishSession(type, session);
    }, { once: true });
  }, [attemptId, finishSession, flushSession, logEvent]);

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
  }, [startOne]);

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
        const session = sessions.current[type];
        if (session && session.recorder.state !== "inactive") session.recorder.stop();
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
    await Promise.all([
      stopOne("SCREEN", true),
      stopOne("CAMERA", true),
    ]);
    // Also wait for segments that were already being finalized after an
    // interruption before allowing the attempt submission request to proceed.
    await Promise.all(
      (["CAMERA", "SCREEN"] as RecordingType[]).flatMap((type) => [...finishing.current[type]])
    );
    streams.current?.camera.getTracks().forEach((track) => track.stop());
    streams.current?.screen.getTracks().forEach((track) => track.stop());
  }, [stopOne]);

  return { state, notice, error, startFromUserGesture, resume, stopAndCompleteAll };
}
