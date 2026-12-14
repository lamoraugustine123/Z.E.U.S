import { useEffect } from "react";
import { useModelStore } from "../stores/modelStore";

export default function ModelSelector() {
  const { models, selection, fetchModels, setSelection, init } = useModelStore();
  useEffect(() => { init(); fetchModels(); }, []);
  return (
    <select
      className="setting-select model-selector"
      value={`${selection.provider || ""}::${selection.model || ""}`}
      onChange={(e) => {
        const [p, m] = e.target.value.split("::");
        setSelection({ provider: p || null, model: m || null });
      }}
    >
      <option value="::">Auto</option>
      {models.map((m: any, i: number) => {
        const hasTools = Array.isArray(m.capabilities) && m.capabilities.includes("tools");
        const label = `${m.provider} — ${m.name || m.model}` + (m.provider === "ollama" && !hasTools ? " (no tools)" : "");
        return (
          <option key={i} value={`${m.provider}::${m.name || m.model}`}>
            {label}
          </option>
        );
      })}
    </select>
  );
}
