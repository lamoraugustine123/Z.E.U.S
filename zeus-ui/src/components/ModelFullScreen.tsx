interface ModelInfoData {
  name: string;
  size?: number;
  digest?: string;
  details?: {
    family?: string;
    families?: string[];
    format?: string;
    parameter_size?: string;
    quantization_level?: string;
  };
}

interface TokenUsageData {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
}

interface ModelFullScreenProps {
  modelInfo: ModelInfoData | null;
  tokenUsage: TokenUsageData | null;
}

export default function ModelFullScreen({ modelInfo, tokenUsage }: ModelFullScreenProps) {
  return (
    <div className="model-info-panel-full">
      <div className="model-info-header">
        <h3>Active model</h3>
      </div>
      <div className="model-info-content">
        {modelInfo ? (
          <>
            <div className="model-info-row">
              <span className="model-info-label">Name</span>
              <span className="model-info-value">{modelInfo.name}</span>
            </div>
            {modelInfo.details?.family && (
              <div className="model-info-row">
                <span className="model-info-label">Family</span>
                <span className="model-info-value">{modelInfo.details.family}</span>
              </div>
            )}
            {modelInfo.details?.parameter_size && (
              <div className="model-info-row">
                <span className="model-info-label">Parameters</span>
                <span className="model-info-value">{modelInfo.details.parameter_size}</span>
              </div>
            )}
            {modelInfo.details?.quantization_level && (
              <div className="model-info-row">
                <span className="model-info-label">Quantization</span>
                <span className="model-info-value">{modelInfo.details.quantization_level}</span>
              </div>
            )}
            {modelInfo.details?.format && (
              <div className="model-info-row">
                <span className="model-info-label">Format</span>
                <span className="model-info-value">{modelInfo.details.format}</span>
              </div>
            )}
            {modelInfo.size && (
              <div className="model-info-row">
                <span className="model-info-label">Size</span>
                <span className="model-info-value">
                  {(modelInfo.size / 1024 / 1024 / 1024).toFixed(2)} GB
                </span>
              </div>
            )}
            {modelInfo.digest && (
              <div className="model-info-row">
                <span className="model-info-label">Digest</span>
                <span className="model-info-value mono">{modelInfo.digest.slice(0, 16)}...</span>
              </div>
            )}
            <div className="model-info-row">
              <span className="model-info-label">Capabilities</span>
              <span className="model-info-value">
                <span className="capability-tag">Chat</span>
                <span className="capability-tag">Tools</span>
                <span className="capability-tag">Thinking</span>
                <span className="capability-tag">Streaming</span>
              </span>
            </div>
            {tokenUsage && (
              <>
                <div className="model-info-row">
                  <span className="model-info-label">Token Usage</span>
                  <span className="model-info-value">
                    <span className="token-tag">Prompt: {tokenUsage.prompt_tokens.toLocaleString()}</span>
                    <span className="token-tag">Completion: {tokenUsage.completion_tokens.toLocaleString()}</span>
                    <span className="token-tag total">Total: {tokenUsage.total_tokens.toLocaleString()}</span>
                  </span>
                </div>
              </>
            )}
          </>
        ) : (
          <div className="model-info-loading">Loading model info...</div>
        )}
      </div>
    </div>
  );
}
