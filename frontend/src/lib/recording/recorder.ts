import { api } from "@/lib/api-client";
import { pickMimeType } from "@/lib/browser";
import type { RecordingType } from "@/types/api";

export interface RecorderCallbacks {
  onStatus?: (message: string) => void;
  onError?: (message: string) => void;
  onStopped?: () => void;
}

export class ChunkedRecorder {
  private recorder: MediaRecorder | null = null;
  private recordingId: string | null = null;
  private queue: Array<{ blob: Blob; sequence: number; chunkId: string }> = [];
  private nextSequence = 0;
  private uploadTask: Promise<void> | null = null;
  private stopped = false;
  private callbacks: RecorderCallbacks;

  constructor(
    private readonly attemptId: string,
    private readonly type: RecordingType,
    private readonly stream: MediaStream,
    callbacks: RecorderCallbacks = {}
  ) {
    this.callbacks = callbacks;
  }

  async start() {
    const started = await api.startRecording(this.attemptId, this.type);
    this.recordingId = started.recording_id;

    const mimeType = pickMimeType();
    this.recorder = mimeType
      ? new MediaRecorder(this.stream, { mimeType })
      : new MediaRecorder(this.stream);

    this.recorder.ondataavailable = (event) => {
      if (event.data.size > 0) {
        this.queue.push({ blob: event.data, sequence: this.nextSequence++, chunkId: crypto.randomUUID() });
        void this.flushQueue().catch(() => undefined);
      }
    };
    this.recorder.onerror = () => {
      this.callbacks.onError?.(`${this.type === "CAMERA" ? "دوربین" : "صفحه‌نمایش"}: خطا در ضبط.`);
    };
    this.recorder.onstop = () => this.callbacks.onStopped?.();

    this.recorder.start(10000);
    this.callbacks.onStatus?.(`${this.type === "CAMERA" ? "دوربین" : "صفحه‌نمایش"}: ضبط فعال شد.`);
  }

  private flushQueue(): Promise<void> {
    if (this.uploadTask) return this.uploadTask;
    if (!this.recordingId || this.queue.length === 0) return Promise.resolve();

    const task = (async () => {
      while (this.queue.length && this.recordingId) {
        const chunk = this.queue[0];
        await api.uploadRecordingChunk(this.recordingId, chunk.blob, chunk.sequence, chunk.chunkId);
        this.queue.shift();
      }
    })();
    this.uploadTask = task;
    void task.then(
      () => undefined,
      () => {
        this.callbacks.onError?.(
          `${this.type === "CAMERA" ? "دوربین" : "صفحه‌نمایش"}: آپلود موقتاً ناموفق بود؛ ثبت نهایی را دوباره امتحان کنید.`
        );
      }
    ).finally(() => {
      if (this.uploadTask === task) this.uploadTask = null;
    });
    return task;
  }

  async stopAndComplete() {
    if (this.stopped) return;
    this.stopped = true;

    await new Promise<void>((resolve) => {
      if (!this.recorder || this.recorder.state === "inactive") return resolve();
      const recorder = this.recorder;
      const old = recorder.onstop;
      recorder.onstop = () => {
        old?.call(recorder, new Event("stop"));
        resolve();
      };
      recorder.stop();
    });

    await this.flushQueue();
    if (this.recordingId) {
      try {
        await api.completeRecording(this.recordingId);
      } catch (error) {
        this.callbacks.onError?.("ثبت پایان ضبط انجام نشد. وضعیت ضبط در پنل HR بررسی شود.");
      }
    }
    this.stream.getTracks().forEach((track) => track.stop());
  }
}
