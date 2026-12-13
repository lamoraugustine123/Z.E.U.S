import { create } from 'zustand';

export type VoiceState =
  | 'idle'
  | 'listening'
  | 'thinking'
  | 'speaking'
  | 'interrupted'
  | 'error';

export type VoiceEvent =
  | 'voice:listening'
  | 'voice:thinking'
  | 'voice:speaking'
  | 'voice:interrupted'
  | 'voice:idle'
  | 'voice:error'
  | 'avatar:expression'
  | 'avatar:gesture'
  | 'tts:audio-start'
  | 'tts:audio-end'
  | 'tts:audio-cancelled';

export interface VoiceSession {
  id: string;
  startedAt: number;
}

interface VoiceStore {
  state: VoiceState;
  session: VoiceSession | null;
  error: string | null;
  setState: (s: VoiceState) => void;
  startSession: () => string;
  endSession: () => void;
  setError: (e: string | null) => void;
  isStale: (id: string) => boolean;
}

let counter = 0;

export const useVoiceStore = create<VoiceStore>((set, get) => ({
  state: 'idle',
  session: null,
  error: null,
  setState: (s) => set({ state: s }),
  startSession: () => {
    const id = `vs-${++counter}-${Date.now()}`;
    set({ session: { id, startedAt: Date.now() }, state: 'listening', error: null });
    return id;
  },
  endSession: () => set({ session: null, state: 'idle' }),
  setError: (e) => set({ error: e, state: 'error' }),
  isStale: (id) => get().session?.id !== id,
}));
