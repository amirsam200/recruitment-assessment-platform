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
  queue: Array<{ blob: Blob; sequence: number; chunkId: string }>;
  nextSequence: number;
  stopped: Promise<void>;
  uploading: Promise<void> | null;
  finishing: Promise<void> | null;
};

export function useAttemptRecorder(attemptId: string, enabled: boolean, initialStreams?: StreamPair | null) {
  const [state, setState] = useState<RecorderState>({ cameraId: null, screenId: null, cameraActive: false, screenActive: false });
  const [cameraStream, setCameraStream] = useState<MediaStream | null>(initialStreams?.camera ?? null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [resuming, setResuming] = useState<Record<RecordingType, boolean>>({ CAMERA: false, SCREEN: false });
  const [starting, setStarting] = useState(false);
  const startingRef = useRef(false);
  const resumingRef = useRef<Record<RecordingType, boolean>>({ CAMERA: false, SCREEN: false });
  const sessions = useRef<Record<RecordingType, RecordingSession | null>>({ CAMERA: null, SCREEN: null });
  const finishing = useRef<Record<RecordingType, Set<Promise<void>>>>({ CAMERA: new Set(), SCREEN: new Set() });
  const streams = useRef<StreamPair | null>(null);
  const interruptionStarted = useRef<Record<RecordingType, number | null>>({ CAMERA: null, SCREEN: null });
  const pendingInterruptionEvents = useRef<Record<RecordingType, EventType | null>>({ CAMERA: null, SCREEN: null });
  const interruptionEventRequests = useRef<Record<RecordingType, Promise<boolean> | null>>({ CAMERA: null, SCREEN: null });
  const initialStreamsStarted = useRef(false);
  const unmountFinalizer = useRef<number | null>(null);

  const flushSession = useCallback(async (type: RecordingType, session: RecordingSession): Promise<void> => {
    if (session.uploading) {
      await session.uploading;
    }
    if (session.queue.length === 0) return;

    const uploadTask = (async () => {
      while (session.queue.length > 0) {
        const chunk = session.queue[0];
        await api.uploadRecordingChunk(session.id, chunk.blob, chunk.sequence, chunk.chunkId);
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

  const logEvent = useCallback(async (type: EventType, durationMs?: number): Promise<boolean> => {
    try {
      await api.createEvent(attemptId, type, durationMs);
      return true;
    } catch {
      return false;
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
      const completed = await api.completeRecording(session.id);
      if (completed.status !== "COMPLETE" || !completed.is_complete) {
        throw new Error(`${type === "CAMERA" ? "دوربین" : "صفحه‌نمایش"}: سرور این بخش از ضبط را کامل تشخیص نداد. تا تکمیل این بخش، بازیابی یا ثبت نهایی آزمون متوقف می‌شود.`);
      }
    })();
    session.finishing = task;
    finishing.current[type].add(task);
    if (sessions.current[type] === session) sessions.current[type] = null;

    // If the final upload or completion request fails, keep the stopped
    // session reachable so a later submit/recovery action can retry its queue.
    // The recorder is already inactive and its stop promise is resolved, so
    // finishSession can safely drain the same pending blobs on the next call.
    void task.then(
      () => {
        if (sessions.current[type] === session) sessions.current[type] = null;
      },
      () => {
        session.finishing = null;
        if (!sessions.current[type]) sessions.current[type] = session;
        setError(`${type === "CAMERA" ? "دوربین" : "صفحه‌نمایش"}: آپلود یا تکمیل ضبط ناموفق بود؛ با برقراری اتصال می‌توانید دوباره ثبت نهایی را انجام دهید.`);
      }
    ).finally(() => {
      finishing.current[type].delete(task);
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
    let recorder: MediaRecorder;
    try {
      recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    } catch (error) {
      // Do not leave an orphan server-side segment if the browser cannot create
      // the MediaRecorder after the API has already opened the segment.
      await api.completeRecording(started.recording_id).catch(() => undefined);
      throw error;
    }
    let resolveStopped!: () => void;
    const stopped = new Promise<void>((resolve) => { resolveStopped = resolve; });
    const session: RecordingSession = {
      id: started.recording_id,
      recorder,
      queue: [],
      nextSequence: 0,
      stopped,
      uploading: null,
      finishing: null,
    };
    sessions.current[type] = session;
    if (type === "CAMERA") setCameraStream(stream);

    recorder.addEventListener("dataavailable", (event) => {
      if (event.data.size > 0) {
        session.queue.push({ blob: event.data, sequence: session.nextSequence++, chunkId: crypto.randomUUID() });
        void flushSession(type, session).catch(() => {
          // The queued chunk remains available for the next flush attempt.
        });
      }
    });
    recorder.addEventListener("stop", resolveStopped, { once: true });
    recorder.addEventListener("error", () => {
      setError(`${type === "CAMERA" ? "دوربین" : "صفحه‌نمایش"}: خطا در ضبط؛ تلاش برای ارسال داده‌های نهایی و بستن این بخش انجام می‌شود.`);
      // MediaRecorder emits its final dataavailable/stop sequence after an
      // error. Route it through the same finalizer so the segment is not left
      // open for the next start request to mark INCOMPLETE as abandoned.
      void finishSession(type, session).catch(() => undefined);
    }, { once: true });
    try {
      recorder.start(10000);
    } catch (startError) {
      // MediaRecorder.start() may throw synchronously even after construction
      // succeeded (for example, if the stream became inactive). In that case
      // no "stop" event is guaranteed, so never route this session through
      // finishSession(), which waits for that event.
      if (sessions.current[type] === session) sessions.current[type] = null;
      resolveStopped();
      await api.completeRecording(started.recording_id).catch(() => undefined);
      throw startError;
    }

    setState((old) => ({
      ...old,
      [`${type === "CAMERA" ? "camera" : "screen"}Id`]: started.recording_id,
      [`${type === "CAMERA" ? "camera" : "screen"}Active`]: true,
    } as RecorderState));

    const track = stream.getVideoTracks()[0];
    track?.addEventListener("ended", () => {
      interruptionStarted.current[type] = Date.now();
      setNotice(`${type === "SCREEN" ? "اشتراک‌گذاری صفحه" : "دوربین"} متوقف شد. حداکثر ۱۲۰ ثانیه برای بازگشت فرصت دارید.`);
      const interruptionEvent: EventType = type === "SCREEN" ? "SCREEN_INTERRUPTED" : "CAMERA_INTERRUPTED";
      pendingInterruptionEvents.current[type] = interruptionEvent;
      if (type === "CAMERA") setCameraStream(null);
      // Keep the first request reachable until it settles. If the candidate
      // resumes quickly, reuse this request instead of creating a duplicate
      // interruption event while the original response is still in flight.
      const interruptionRequest = logEvent(interruptionEvent);
      interruptionEventRequests.current[type] = interruptionRequest;
      void interruptionRequest.then((saved) => {
        if (interruptionEventRequests.current[type] === interruptionRequest) {
          interruptionEventRequests.current[type] = null;
        }
        if (saved && pendingInterruptionEvents.current[type] === interruptionEvent) {
          pendingInterruptionEvents.current[type] = null;
        } else if (!saved) {
          setError("ثبت قطع ضبط در سرور انجام نشد؛ پس از اتصال دوباره تلاش می‌شود.");
        }
      });
      setState((old) => ({ ...old, [`${type === "SCREEN" ? "screen" : "camera"}Active`]: false }));
      // Every interruption closes its own segment. A later resume creates a
      // new session and cannot overwrite the previous segment's recording ID.
      void finishSession(type, session).catch(() => undefined);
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
    try {
      // Retry any segment whose previous rollback could not finish before
      // replacing its session reference with a new recording.
      for (const type of ["CAMERA", "SCREEN"] as RecordingType[]) {
        const pending = sessions.current[type];
        if (pending) await finishSession(type, pending);
        await Promise.all([...finishing.current[type]]);
      }
      // Treat camera + screen startup as one operation. If either segment
      // cannot start, finalize anything already opened and release both streams.
      await startOne("CAMERA", pair.camera);
      await startOne("SCREEN", pair.screen);
    } catch (startError) {
      await Promise.all([
        stopOne("CAMERA", true).catch(() => undefined),
        stopOne("SCREEN", true).catch(() => undefined),
      ]);
      pair.camera.getTracks().forEach((track) => track.stop());
      pair.screen.getTracks().forEach((track) => track.stop());
      streams.current = null;
      setCameraStream(null);
      setState((old) => ({ ...old, cameraActive: false, screenActive: false }));
      setError("فعال‌سازی هم‌زمان دوربین و صفحه‌نمایش کامل نشد. مجوزها و اتصال را بررسی کنید و دوباره تلاش کنید.");
      throw startError;
    }
  }, [finishSession, startOne, stopOne]);

  const startFromUserGesture = useCallback(async () => {
    if (startingRef.current) return;
    startingRef.current = true;
    setStarting(true);
    try {
      const pair = await acquire();
      await startWithStreams(pair);
    } catch {
      // Permission denial and partial startup are expected recovery paths;
      // surface them in the candidate UI rather than leaking an unhandled rejection.
      setError("فعال‌سازی ضبط انجام نشد. مجوز دوربین و اشتراک صفحه و اتصال شبکه را بررسی کنید.");
    } finally {
      startingRef.current = false;
      setStarting(false);
    }
  }, [acquire, startWithStreams]);

  const resume = useCallback(async (type: RecordingType) => {
    if (resumingRef.current[type]) return;
    resumingRef.current[type] = true;
    setResuming((old) => ({ ...old, [type]: true }));
    const previousStreams = streams.current;
    let newStream: MediaStream | null = null;
    try {
      newStream = type === "SCREEN"
        ? await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false })
        : await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      if (type === "SCREEN") streams.current = { camera: streams.current?.camera ?? newStream, screen: newStream };
      else streams.current = { camera: newStream, screen: streams.current?.screen ?? newStream };
      interruptionStarted.current[type] = null;
      const pendingEvent = pendingInterruptionEvents.current[type];
      if (pendingEvent) {
        const inFlightRequest = interruptionEventRequests.current[type];
        const saved = inFlightRequest
          ? await inFlightRequest
          : await logEvent(pendingEvent);
        if (!saved) {
          newStream.getTracks().forEach((track) => track.stop());
          throw new Error("ثبت وقفه در سرور ناموفق بود.");
        }
        if (pendingInterruptionEvents.current[type] === pendingEvent) {
          pendingInterruptionEvents.current[type] = null;
        }
        if (interruptionEventRequests.current[type] === inFlightRequest) {
          interruptionEventRequests.current[type] = null;
        }
      }
      // Wait for any in-flight finalization. A previous attempt may have
      // failed after the track ended; in that case finishSession restores the
      // stopped session so its queued chunks remain reachable. Retry that
      // segment before assigning a new session to this recording type.
      await Promise.all([...finishing.current[type]].map((task) => task.catch(() => undefined)));
      const pendingSession = sessions.current[type];
      if (pendingSession) {
        await finishSession(type, pendingSession);
      }
      await Promise.all([...finishing.current[type]].map((task) => task.catch(() => undefined)));
      await startOne(type, newStream);
      // A successful recovery supersedes any stale warning from the interruption.
      setError("");

      // A single resumed stream must not clear a pause if the other stream is
      // still interrupted. The server closes the pause only after this event.
      const cameraLive = !!streams.current?.camera.getVideoTracks().some((track) => track.readyState === "live");
      const screenLive = !!streams.current?.screen.getVideoTracks().some((track) => track.readyState === "live");
      if (cameraLive && screenLive) {
        setNotice("");
      } else {
        setNotice("برای ادامه آزمون، هر دو ضبط دوربین و صفحه‌نمایش باید فعال باشند.");
      }
    } catch {
      newStream?.getTracks().forEach((track) => track.stop());
      streams.current = previousStreams;
      setError(`بازگشت ${type === "SCREEN" ? "صفحه‌نمایش" : "دوربین"} انجام نشد. ابتدا اتصال شبکه و مجوز ضبط را بررسی کنید.`);
    } finally {
      resumingRef.current[type] = false;
      setResuming((old) => ({ ...old, [type]: false }));
    }
  }, [finishSession, logEvent, startOne]);

  useEffect(() => {
    if (!enabled || !initialStreams || initialStreamsStarted.current) return;
    initialStreamsStarted.current = true;
    void (async () => {
      await startWithStreams(initialStreams);
    })().catch(() => setError("فعال‌سازی ضبط انجام نشد. لطفاً مجوزهای مرورگر را بررسی کنید."));
  }, [enabled, initialStreams, startWithStreams]);

  useEffect(() => {
    // React Strict Mode replays effect setup/cleanup once in development.
    // Cancel a deferred unmount finalizer when the effect is immediately set
    // up again, so the replay cannot stop freshly acquired camera/screen tracks.
    if (unmountFinalizer.current !== null) {
      window.clearTimeout(unmountFinalizer.current);
      unmountFinalizer.current = null;
    }

    // pagehide fires for refresh, tab close and full-document navigation.
    // Reuse the normal finalizer so the final dataavailable event is drained
    // and a segment is marked COMPLETE only after every queued chunk is stored.
    const finalizeOnExit = () => {
      const pending: Promise<void>[] = [];
      for (const type of ["CAMERA", "SCREEN"] as RecordingType[]) {
        const session = sessions.current[type];
        if (session) {
          pending.push(finishSession(type, session).catch(() => undefined));
        } else {
          pending.push(...[...finishing.current[type]].map((task) => task.catch(() => undefined)));
        }
      }
      void Promise.all(pending).finally(() => {
        const activeStreams = streams.current;
        activeStreams?.camera.getTracks().forEach((track) => track.stop());
        activeStreams?.screen.getTracks().forEach((track) => track.stop());
        streams.current = null;
        setCameraStream(null);
      });
    };

    // Start the same idempotent finalization as early as the browser signals
    // a document unload. pagehide remains as a fallback for lifecycle paths
    // where beforeunload is not dispatched.
    window.addEventListener("beforeunload", finalizeOnExit);
    window.addEventListener("pagehide", finalizeOnExit);
    return () => {
      window.removeEventListener("beforeunload", finalizeOnExit);
      window.removeEventListener("pagehide", finalizeOnExit);
      // Defer in-app unmount cleanup by one task. Strict Mode immediately
      // re-runs effect setup after its development-only cleanup; that setup
      // cancels this timer. A real unmount has no subsequent setup, so capture
      // is finalized on the next task. pagehide/beforeunload remain immediate.
      unmountFinalizer.current = window.setTimeout(() => {
        unmountFinalizer.current = null;
        finalizeOnExit();
      }, 0);
    };
  }, [finishSession]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      for (const type of ["CAMERA", "SCREEN"] as RecordingType[]) {
        const startedAt = interruptionStarted.current[type];
        if (startedAt && Date.now() - startedAt >= 120000) {
          interruptionStarted.current[type] = null;
          // CandidateExam polls the server every five seconds; that request
          // applies the authoritative pause deadline without duplicating events.
          setError(`${type === "SCREEN" ? "ضبط صفحه‌نمایش" : "ضبط دوربین"} بیش از ۱۲۰ ثانیه قطع بوده است. آزمون در وضعیت Interrupted قرار می‌گیرد.`);
        }
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [logEvent]);

  const stopAndCompleteAll = useCallback(async () => {
    try {
      await Promise.all([
        stopOne("SCREEN", true),
        stopOne("CAMERA", true),
      ]);
      // Also wait for segments that were already being finalized after an
      // interruption before allowing the attempt submission request to proceed.
      await Promise.all(
        (["CAMERA", "SCREEN"] as RecordingType[]).flatMap((type) => [...finishing.current[type]])
      );
    } finally {
      // Never leave camera/screen capture running after submission or a lost session,
      // even when an upload/finalization failed.
      streams.current?.camera.getTracks().forEach((track) => track.stop());
      streams.current?.screen.getTracks().forEach((track) => track.stop());
      streams.current = null;
      setCameraStream(null);
      setState((old) => ({ ...old, cameraActive: false, screenActive: false }));
    }
  }, [stopOne]);

  return { state, notice, error, resuming, starting, cameraStream, startFromUserGesture, resume, stopAndCompleteAll };
}
