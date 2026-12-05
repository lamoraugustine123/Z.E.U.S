import { create } from "zustand";

interface PluginStore {
  plugins: string[];
  enabled: string[];
  toggle: (name: string) => void;
}

export const usePluginStore = create<PluginStore>((set) => ({
  plugins: [],
  enabled: [],
  toggle: (name) =>
    set((s) => ({
      enabled: s.enabled.includes(name)
        ? s.enabled.filter((n) => n !== name)
        : [...s.enabled, name],
    })),
}));
