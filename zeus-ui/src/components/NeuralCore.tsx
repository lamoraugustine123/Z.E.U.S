import { useEffect, useState, useRef } from "react";
import { useZeusApi } from "../hooks/useZeusApi";
import type { ModelInfo as Model } from "../types";

interface NeuralCoreProps {
  activeModel?: string;
}

export default function NeuralCore({ activeModel }: NeuralCoreProps) {
  const [models, setModels] = useState<Model[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showContent, setShowContent] = useState(false);
  const loadStartRef = useRef<number>(Date.now());
  const api = useZeusApi();

  useEffect(() => {
    let mounted = true;
    async function fetchModels() {
      loadStartRef.current = Date.now();
      try {
        setLoading(true);
        setShowContent(false);
        const data = await api.listModels("all");
        if (!mounted) return;
        setModels(data || []);
      } catch (err) {
        if (!mounted) return;
        setError("Failed to load models");
        console.error(err);
      } finally {
        if (!mounted) return;
        const elapsed = Date.now() - loadStartRef.current;
        const minLoadTime = 300;
        const remaining = Math.max(0, minLoadTime - elapsed);
        setTimeout(() => {
          setLoading(false);
          setShowContent(true);
        }, remaining);
      }
    }
    fetchModels();
    const handler = () => fetchModels();
    window.addEventListener("zeus-provider-changed", handler);
    return () => { mounted = false; window.removeEventListener("zeus-provider-changed", handler); };
  }, [api]);

  function formatSize(bytes: number): string {
    if (bytes === 0) return "0 B";
    const k = 1024;
    const sizes = ["B", "KB", "MB", "GB", "TB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + " " + sizes[i];
  }

  function getActiveModel(): Model | null {
    if (!activeModel) return null;
    const match = models.find(m => m.name === activeModel || m.model === activeModel);
    if (match) return match;
    return { name: activeModel, provider: activeModel.includes("/") ? "openrouter" : "ollama" };
  }

  const active = getActiveModel();

  if (loading && !showContent) {
    return (
      <div className="neural-core">
        <div className="neural-core-header">
          <h2>NEURAL CORE</h2>
          <div className="loading-spinner" />
        </div>
        <div className="model-list skeleton">
          <div className="skeleton-item" />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="neural-core">
        <div className="neural-core-header">
          <h2>NEURAL CORE</h2>
        </div>
        <div className="model-list error">{error}</div>
      </div>
    );
  }

  return (
    <div className="neural-core">
      <div className="neural-core-header">
        <h2>NEURAL CORE</h2>
        {active && <span className="model-badge">ACTIVE</span>}
      </div>
      
      <div className="model-list">
        {active && active.name ? (
          <div className="model-item active-model">
            <div className="model-info">
              <div className="model-icon">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                  <path d="M12 2a4 4 0 0 1 4 4v2a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V6a4 4 0 0 1 4-4h6z" />
                  <path d="M12 18h.01" />
                  <path d="M12 14h.01" />
                  <path d="M12 10h.01" />
                  <path d="M12 6h.01" />
                </svg>
              </div>
              <div className="model-details">
                <div className="model-name">{active.name}</div>
                <div className="model-tags">
                  {active.provider && <span className="model-tag">{active.provider}</span>}
                  {active.cost_tier && <span className="model-tag">{active.cost_tier}</span>}
                  {active.is_default && <span className="model-tag">DEFAULT</span>}
                  {active.details?.family && <span className="model-tag">{active.details.family}</span>}
                  {active.details?.parameter_size && <span className="model-tag">{active.details.parameter_size}</span>}
                  {active.details?.quantization_level && <span className="model-tag">{active.details.quantization_level}</span>}
                </div>
              </div>
            </div>
            <div className="model-size">{active.size ? formatSize(active.size) : '—'}</div>
            <div className="active-indicator" />
          </div>
        ) : (
          <div className="no-models">
            <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" style={{marginBottom: 12, opacity: 0.5}}>
              <path d="M12 2a4 4 0 0 1 4 4v2a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V6a4 4 0 0 1 4-4h6z" />
              <line x1="12" y1="18" x2="12.01" y2="18" />
            </svg>
            No active model
            <br />
            <span className="hint">Select a model in chat</span>
          </div>
        )}
      </div>
    </div>
  );
}