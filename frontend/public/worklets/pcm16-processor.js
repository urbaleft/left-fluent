/**
 * LEFT Fluent — PCM 16kHz 16-bit Signed Mono AudioWorkletProcessor + Voice Activity RMS
 * Resamples hardware sampleRate (44.1kHz / 48kHz on iOS Safari & Android) to 16000 Hz,
 * emits transferable Int16 Little-Endian frames (30ms / 480 samples) + RMS level for
 * waveform visualization and instant client-side barge-in detection.
 */
class Pcm16CaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this._targetRate = 16000;
    this._frameSamples = 480; // 30 ms at 16kHz
    this._buffer = new Int16Array(this._frameSamples);
    this._writeIndex = 0;
    this._sumSquares = 0;
    this._phase = 0;
  }

  process(inputs) {
    const input = inputs[0];
    if (!input || !input[0] || input[0].length === 0) {
      return true;
    }

    const channelData = input[0];
    const ratio = sampleRate / this._targetRate;

    while (this._phase < channelData.length) {
      const idx = Math.floor(this._phase);
      const frac = this._phase - idx;
      const s0 = channelData[idx] ?? 0;
      const s1 = channelData[Math.min(idx + 1, channelData.length - 1)] ?? s0;
      const interpolated = s0 + (s1 - s0) * frac;
      const clamped = Math.max(-1, Math.min(1, interpolated));

      this._sumSquares += clamped * clamped;
      this._buffer[this._writeIndex++] =
        clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;

      if (this._writeIndex >= this._frameSamples) {
        const rms = Math.sqrt(this._sumSquares / this._frameSamples);
        const pcmCopy = this._buffer.slice().buffer;
        this.port.postMessage({ pcm: pcmCopy, rms }, [pcmCopy]);
        this._writeIndex = 0;
        this._sumSquares = 0;
      }

      this._phase += ratio;
    }

    this._phase -= channelData.length;
    return true;
  }
}

registerProcessor("pcm16-capture-processor", Pcm16CaptureProcessor);
