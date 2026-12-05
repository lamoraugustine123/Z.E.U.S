import { create } from "zustand";

interface SettingsStore {
  theme: string;
  setTheme: (theme: string) => void;
}

export const useSettingsStore = create<SettingsStore>((set) => ({
  theme: "system",
  setTheme: (theme) => set({ theme }),
}));
