import { useCallback, useRef, useState } from "react";

export function useAudioPlayer() {
  const ctxRef = useRef<AudioContext | null>(null);
  const sourceRef = useRef<AudioBufferSourceNode | null>(null);
  const [playing, setPlaying] = useState(false);

  const getContext = () => {
    if (!ctxRef.current) ctxRef.current = new AudioContext();
    return ctxRef.current;
  };

  const play = useCallback(async (arrayBuffer: ArrayBuffer) => {
    const ctx = getContext();
    const buf = await ctx.decodeAudioData(arrayBuffer.slice(0));
    if (sourceRef.current) {
      try { sourceRef.current.stop(); } catch {}
    }
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(ctx.destination);
    src.onended = () => setPlaying(false);
    sourceRef.current = src;
    setPlaying(true);
    src.start();
  }, []);

  const stop = useCallback(() => {
    if (sourceRef.current) {
      try { sourceRef.current.stop(); } catch {}
      sourceRef.current = null;
    }
    setPlaying(false);
  }, []);

  return { play, stop, playing };
}
