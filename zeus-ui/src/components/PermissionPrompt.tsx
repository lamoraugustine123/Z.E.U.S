import { useState } from "react";
import { useZeusApi } from "../hooks/useZeusApi";

interface PermissionPromptProps {
  open: boolean;
  onClose: () => void;
  capability: string;
  description: string;
  highRisk: boolean;
  previouslyDenied?: boolean;
  onGrant: () => void;
  onDeny: () => void;
  loading: boolean;
}

export default function PermissionPrompt({
  open,
  onClose,
  capability,
  description,
  highRisk,
  previouslyDenied = false,
  onGrant,
  onDeny,
  loading,
}: PermissionPromptProps) {
  const api = useZeusApi();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handleGrant = async () => {
    setBusy(true);
    setError(null);
    try {
      const res: any = await api.grantPermission(capability);
      if (res?.error) throw new Error(res.error);
      onGrant();
    } catch (err) {
      console.error("Failed to grant permission", err);
      setError("Could not save the permission — the backend may be unreachable. Try again.");
    } finally {
      setBusy(false);
    }
  };

  const handleDeny = async () => {
    setBusy(true);
    setError(null);
    try {
      const res: any = await api.denyPermission(capability);
      if (res?.error) throw new Error(res.error);
      onDeny();
    } catch (err) {
      console.error("Failed to deny permission", err);
      setError("Could not save the decision — the backend may be unreachable. Try again.");
    } finally {
      setBusy(false);
    }
  };

  const risk = highRisk
    ? { label: "HIGH RISK", color: "var(--accent-red)", bg: "color-mix(in srgb, var(--accent-red) 10%, transparent)", border: "color-mix(in srgb, var(--accent-red) 35%, transparent)" }
    : { label: "STANDARD", color: "var(--accent-green)", bg: "color-mix(in srgb, var(--accent-green) 10%, transparent)", border: "color-mix(in srgb, var(--accent-green) 35%, transparent)" };

  const disabled = loading || busy;

  return (
    <div className="permission-prompt-overlay" onClick={busy ? undefined : onClose}>
      <div className="permission-prompt" onClick={(e) => e.stopPropagation()} role="alertdialog" aria-modal="true" aria-label={`Permission required for ${capability}`}>
        <div className="prompt-header">
          <div className="prompt-icon">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <path d="M12 3l7 3v5c0 5-3.5 8-7 10-3.5-2-7-5-7-10V6l7-3z" />
            </svg>
          </div>
          <div className="prompt-title-group">
            <h3>Permission Required</h3>
            <span className="prompt-risk" style={{ background: risk.bg, color: risk.color, borderColor: risk.border }}>
              {risk.label}
            </span>
          </div>
        </div>

        <div className="prompt-capability">
          <code>{capability}</code>
        </div>

        <p className="prompt-description">{description}</p>

        <div className="prompt-details">
          <span className="detail-item">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              <path d="M9 12l2 2 4-4" />
            </svg>
            ZEUS needs this to complete your request
          </span>
          <span className="detail-item">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="10" />
              <path d="M12 6v6l4 2" />
            </svg>
            One-time grant for this session
          </span>
          {previouslyDenied && (
            <span className="detail-item">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
                <path d="M3 3v5h5" />
                <path d="M12 7v5l4 2" />
              </svg>
              You denied this before — grant now to allow this request
            </span>
          )}
        </div>

        {error && <p className="prompt-error" role="alert">{error}</p>}

        <div className="prompt-actions">
          <button
            className="prompt-btn prompt-deny"
            onClick={handleDeny}
            disabled={disabled}
          >
            Deny
          </button>
          <button
            className="prompt-btn prompt-grant"
            onClick={handleGrant}
            disabled={disabled}
            autoFocus
          >
            {busy ? "Saving..." : "Grant Permission"}
          </button>
        </div>

        <button className="prompt-dismiss" onClick={onClose} disabled={busy} aria-label="Dismiss">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <line x1="18" y1="6" x2="6" y2="18" />
            <line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        </button>
      </div>
    </div>
  );
}
