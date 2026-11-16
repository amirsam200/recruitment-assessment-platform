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
  private queue: Blob[] = [];
  private uploading = false;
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
        this.queue.push(event.data);
        void this.flushQueue();
      }
    };
    this.recorder.onerror = () => {
      this.callbacks.onError?.(`${this.type === "CAMERA" ? "دوربین" : "صفحه‌نمایش"}: خطا در ضبط.`);
    };
    this.recorder.onstop = () => this.callbacks.onStopped?.();

    this.recorder.start(10000);
    this.callbacks.onStatus?.(`${this.type === "CAMERA" ? "دوربین" : "صفحه‌نمایش"}: ضبط فعال شد.`);
  }

  private async flushQueue() {
    if (this.uploading || !this.recordingId || this.queue.length === 0) return;
    this.uploading = true;
    try {
      while (this.queue.length && this.recordingId) {
        const blob = this.queue[0];
        await api.uploadRecordingChunk(this.recordingId, blob);
        this.queue.shift();
      }
    } catch (error) {
      this.callbacks.onError?.(
        `${this.type === "CAMERA" ? "دوربین" : "صفحه‌نمایش"}: آپلود موقتاً ناموفق بود؛ تلاش بعدی انجام می‌شود.`
      );
      setTimeout(() => void this.flushQueue(), 3000);
    } finally {
      this.uploading = false;
    }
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
