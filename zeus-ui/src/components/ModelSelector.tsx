import { useEffect, useRef, useState } from "react";
import { useModelStore } from "../stores/modelStore";

export default function ModelSelector() {
  const { models, selection, fetchModels, setSelection, init } = useModelStore();
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const popoverRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    init();
    fetchModels();
  }, []);

  useEffect(() => {
    if (!open) return;
    function onDocClick(e: MouseEvent) {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [open]);

  useEffect(() => {
    if (!open || !popoverRef.current || !rootRef.current) return;
    const el = popoverRef.current;
    const r = rootRef.current.getBoundingClientRect();
    el.style.top = `${Math.min(r.bottom + 6, window.innerHeight - el.offsetHeight - 8)}px`;
    el.style.left = `${Math.max(8, Math.min(r.left, window.innerWidth - el.offsetWidth - 8))}px`;
    el.style.width = `${Math.min(320, window.innerWidth - 16)}px`;
  }, [open]);

  const current = selection.model
    ? `${selection.provider || ""} — ${selection.model}`
    : "Auto";

  return (
    <div className="model-selector" ref={rootRef}>
      <button
        type="button"
        className="model-selector-trigger"
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="listbox"
        aria-expanded={open}
      >
        {current}
      </button>
      {open && (
        <div className="model-selector-popover" ref={popoverRef} role="listbox">
          <div className="model-selector-option" onClick={() => { setSelection({ provider: null, model: null }); setOpen(false); }}>
            <span>Auto</span>
          </div>
          {models.map((m: any, i: number) => {
            const hasTools = Array.isArray(m.capabilities) && m.capabilities.includes("tools");
            const label = `${m.provider} — ${m.name || m.model}` + (m.provider === "ollama" && !hasTools ? " (no tools)" : "");
            return (
              <div
                key={i}
                className="model-selector-option"
                style={{ animationDelay: `${i * 40}ms` }}
                onClick={() => {
                  setSelection({ provider: m.provider, model: m.name || m.model });
                  setOpen(false);
                }}
              >
                <span>{label}</span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
