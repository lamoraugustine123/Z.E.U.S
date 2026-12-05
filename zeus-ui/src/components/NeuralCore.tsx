import { useEffect, useState, useRef } from "react";
import { useZeusApi } from "../hooks/useZeusApi";

interface Model {
  name: string;
  size: number;
  digest?: string;
  details?: {
    format?: string;
    family?: string;
    parameter_size?: string;
    quantization_level?: string;
  };
  modified_at?: string;
}

export default function NeuralCore() {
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
        const data = await api.listModels();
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
    return () => { mounted = false; };
  }, [api]);

  function formatSize(bytes: number): string {
    if (bytes === 0) return "0 B";
    const k = 1024;
    const sizes = ["B", "KB", "MB", "GB", "TB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + " " + sizes[i];
  }

  if (loading && !showContent) {
    return (
      <div className="neural-core">
        <div className="neural-core-header">
          <h2>NEURAL CORE</h2>
          <div className="loading-spinner" />
        </div>
        <div className="model-list skeleton">
          <div className="skeleton-item" />
          <div className="skeleton-item" />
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
        <span className="model-count">{models.length} model{models.length !== 1 ? "s" : ""}</span>
      </div>
      <div className="model-list">
        {models.length === 0 ? (
          <div className="no-models">
            <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" style={{marginBottom: 12, opacity: 0.5}}>
              <path d="M12 2a4 4 0 0 1 4 4v2a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V6a4 4 0 0 1 4-4h6z" />
              <line x1="12" y1="18" x2="12.01" y2="18" />
            </svg>
            No models installed
            <br />
            <span className="hint">Pull models via <code>ollama pull</code></span>
          </div>
        ) : (
          models.map((model) => (
            <div key={model.name} className="model-item">
              <div className="model-info">
                <div className="model-icon">
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                    <path d="M12 2a4 4 0 0 1 4 4v2a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V6a4 4 0 0 1 4-4h6z" />
                    <path d="M12 18h.01" />
                    <path d="M12 14h.01" />
                    <path d="M12 10h.01" />
                    <path d="M12 6h.01" />
                  </svg>
                </div>
                <div className="model-details">
                  <div className="model-name">{model.name}</div>
                  <div className="model-tags">
                    {model.details?.family && <span className="model-tag">{model.details.family}</span>}
                    {model.details?.parameter_size && <span className="model-tag">{model.details.parameter_size}</span>}
                    {model.details?.quantization_level && <span className="model-tag">{model.details.quantization_level}</span>}
                  </div>
                </div>
              </div>
              <div className="model-size">{formatSize(model.size)}</div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}