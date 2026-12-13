import { create } from "zustand";
import { apiRequest } from "../services/api";

export interface ModelSelection {
  provider: string | null;
  model: string | null;
}

interface ModelState {
  selection: ModelSelection;
  lastUsed: { provider: string | null; model: string | null } | null;
  models: any[];
  loading: boolean;
  fetchModels: () => Promise<void>;
  setSelection: (s: ModelSelection) => Promise<void>;
  init: () => Promise<void>;
}

export const useModelStore = create<ModelState>((set, get) => ({
  selection: { provider: null, model: null },
  lastUsed: null,
  models: [],
  loading: false,
  fetchModels: async () => {
    try {
      const m = await apiRequest("/models?provider=all");
      set({ models: m });
    } catch {}
  },
  setSelection: async (s) => {
    const prev = get().selection;
    set({ selection: s });
    try {
      localStorage.setItem("zeus-active-model", s.model || "");
      localStorage.setItem("zeus-active-provider", s.provider || "");
      await apiRequest("/models/active", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ provider: s.provider, model: s.model }) });
    } catch {
      set({ selection: prev });
    }
  },
  init: async () => {
    try {
      const res = await apiRequest("/models/active");
      set({ selection: { provider: res.provider, model: res.model } });
      localStorage.setItem("zeus-active-model", res.model || "");
      localStorage.setItem("zeus-active-provider", res.provider || "");
    } catch {}
  },
}));
