import { useEffect, useState } from "react";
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
  const api = useZeusApi();

  useEffect(() => {
    async function fetchModels() {
      try {
        setLoading(true);
        const data = await api.listModels();
        setModels(data || []);
      } catch (err) {
        setError("Failed to load models");
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    fetchModels();
  }, [api]);

  function formatSize(bytes: number): string {
    if (bytes === 0) return "0 B";
    const k = 1024;
    const sizes = ["B", "KB", "MB", "GB", "TB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + " " + sizes[i];
  }

  if (loading) {
    return (
      <div className="neural-core">
        <div className="neural-core-header">
          <h2>NEURAL CORE</h2>
          <div className="loading-spinner" />
        </div>
        <div className="model-list">Loading models...</div>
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
          <div className="no-models">No models installed. Pull models via Ollama.</div>
        ) : (
          models.map((model) => (
            <div key={model.name} className="model-item">
              <div className="model-info">
                <div className="model-name">{model.name}</div>
                <div className="model-details">
                  {model.details?.family && <span className="model-tag">{model.details.family}</span>}
                  {model.details?.parameter_size && <span className="model-tag">{model.details.parameter_size}</span>}
                  {model.details?.quantization_level && <span className="model-tag">{model.details.quantization_level}</span>}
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