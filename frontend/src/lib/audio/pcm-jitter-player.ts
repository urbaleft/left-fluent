/**
 * 24kHz PCM Jitter Buffer Player on Web Audio API with Instant Barge-In Flush.
 * Eliminates crackles/underruns on iOS Safari standalone & Chrome Android.
 */

export class PcmJitterPlayer {
  private readonly ctx: AudioContext;
  private readonly sampleRate: number;
  private readonly prebufferSec: number;
  private nextScheduledTime = 0;
  private activeSources = new Set<AudioBufferSourceNode>();

  constructor(ctx: AudioContext, sampleRate = 24000, prebufferSec = 0.07) {
    this.ctx = ctx;
    this.sampleRate = sampleRate;
    this.prebufferSec = prebufferSec;
  }

  public get isPlaying(): boolean {
    return (
      this.activeSources.size > 0 &&
      this.nextScheduledTime > this.ctx.currentTime
    );
  }

  public enqueueBase64Pcm16(base64Data: string): void {
    const binary = window.atob(base64Data);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) {
      bytes[i] = binary.charCodeAt(i);
    }
    this.enqueuePcm16Buffer(bytes.buffer);
  }

  public enqueuePcm16Buffer(arrayBuffer: ArrayBuffer): void {
    const sampleCount = Math.floor(arrayBuffer.byteLength / 2);
    if (sampleCount <= 0) {
      return;
    }

    const view = new DataView(arrayBuffer);
    const audioBuffer = this.ctx.createBuffer(1, sampleCount, this.sampleRate);
    const channel = audioBuffer.getChannelData(0);

    // Apply 24-sample (~1ms) micro-ramp on boundaries to prevent click artifacts
    const rampSamples = Math.min(24, Math.floor(sampleCount / 4));
    for (let i = 0; i < sampleCount; i++) {
      const int16 = view.getInt16(i * 2, true);
      let floatSample = int16 / 32768.0;
      if (i < rampSamples && rampSamples > 0) {
        floatSample *= i / rampSamples;
      } else if (i >= sampleCount - rampSamples && rampSamples > 0) {
        floatSample *= (sampleCount - 1 - i) / rampSamples;
      }
      channel[i] = floatSample;
    }

    const now = this.ctx.currentTime;
    const startAt =
      this.nextScheduledTime <= now
        ? now + this.prebufferSec
        : this.nextScheduledTime;

    const source = this.ctx.createBufferSource();
    source.buffer = audioBuffer;
    source.connect(this.ctx.destination);

    this.activeSources.add(source);
    source.onended = () => {
      this.activeSources.delete(source);
    };

    source.start(startAt);
    this.nextScheduledTime = startAt + audioBuffer.duration;
  }

  /**
   * Immediately flush local playback queue when the learner interrupts (barge-in).
   */
  public bargeInFlush(): void {
    for (const src of this.activeSources) {
      try {
        src.stop(0);
        src.disconnect();
      } catch {
        // Ignore already stopped sources
      }
    }
    this.activeSources.clear();
    this.nextScheduledTime = 0;
  }
}
