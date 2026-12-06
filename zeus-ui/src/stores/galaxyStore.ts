import { create } from "zustand";

export interface GalaxyNote {
  id: string;
  content: string;
  fullContent?: string;
  position: [number, number, number];
  embedding?: number[];
  role: "user" | "assistant";
  timestamp: string;
  angle?: number;
  radius?: number;
}

interface GalaxyStore {
  notes: GalaxyNote[];
  addNote: (note: GalaxyNote) => void;
  setNotes: (notes: GalaxyNote[]) => void;
  clear: () => void;
}

export const useGalaxyStore = create<GalaxyStore>((set) => ({
  notes: [],
  addNote: (note) => set((s) => ({ notes: [...s.notes, note] })),
  setNotes: (notes) => set({ notes }),
  clear: () => set({ notes: [] }),
}));


function messageToNote(msg: any, index: number): GalaxyNote {
  const spiralArm = index % 3;
  const armOffset = (spiralArm * Math.PI * 2) / 3;
  const baseRadius = 1.5;
  const growth = Math.min(index * 0.15, 8);
  const radius = baseRadius + growth;
  const theta = armOffset + index * 0.5 + Math.sin(index * 0.3) * 0.5;
  const phi = Math.PI / 2 + Math.sin(index * 0.7) * 0.3;
  
  const x = radius * Math.sin(phi) * Math.cos(theta);
  const y = radius * Math.sin(phi) * Math.sin(theta) + Math.sin(index * 0.5) * 0.5;
  const z = radius * Math.cos(phi);
  
  return {
    id: `msg-${msg.id}`,
    content: msg.content.slice(0, 100) + (msg.content.length > 100 ? "..." : ""),
    fullContent: msg.content,
    position: [x, y, z],
    role: msg.role,
    timestamp: msg.timestamp,
    angle: theta,
    radius,
  };
}

export { messageToNote };