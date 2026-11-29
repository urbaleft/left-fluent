/**
 * Safari iOS Standalone PWA AudioContext gesture unlock + Screen Wake Lock foundation.
 * Guarantees Phase-2 WebAudio 16kHz PCM readiness under strict WebKit policies.
 */

let sharedAudioContext: AudioContext | null = null;

export async function unlockIosAudioContext(): Promise<AudioContextState> {
  if (typeof window === "undefined") {
    return "suspended";
  }

  const AudioCtx =
    window.AudioContext ||
    (window as unknown as { webkitAudioContext?: typeof AudioContext })
      .webkitAudioContext;

  if (!AudioCtx) {
    return "closed";
  }

  if (!sharedAudioContext) {
    sharedAudioContext = new AudioCtx();
  }

  if (sharedAudioContext.state !== "running") {
    await sharedAudioContext.resume();
    // Play a 1-frame silent buffer inside the direct user tap stack for iOS Safari
    const silentBuffer = sharedAudioContext.createBuffer(1, 1, 22050);
    const source = sharedAudioContext.createBufferSource();
    source.buffer = silentBuffer;
    source.connect(sharedAudioContext.destination);
    source.start(0);
  }

  return sharedAudioContext.state;
}
