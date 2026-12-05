import { useState, useEffect } from "react";
import { useZeusApi } from "../hooks/useZeusApi";

export interface PendingPermission {
  capability: string;
  description: string;
  high_risk: boolean;
}

export default function PermissionDialog({
  open,
  onClose,
  onPermissionGranted,
}: {
  open: boolean;
  onClose: () => void;
  onPermissionGranted: () => void;
}) {
  const [permissions, setPermissions] = useState<PendingPermission[]>([]);
  const [loading, setLoading] = useState(false);
  const api = useZeusApi();

  useEffect(() => {
    if (!open) return;
    loadPermissions();
  }, [open]);

  async function loadPermissions() {
    try {
      const perms = await api.listPermissions();
      const pending = perms.filter(
        (p: any) => p.needs_prompt && !p.granted
      );
      setPermissions(
        pending.map((p: any) => ({
          capability: p.capability,
          description: p.description,
          high_risk: p.high_risk,
        }))
      );
    } catch (err) {
      console.error("Failed to load permissions", err);
    }
  }

  async function handleGrant(cap: string) {
    setLoading(true);
    try {
      await api.grantPermission(cap);
      setPermissions((prev) => prev.filter((p) => p.capability !== cap));
      if (permissions.length === 1) {
        onPermissionGranted();
      }
    } catch (err) {
      console.error("Failed to grant permission", err);
    } finally {
      setLoading(false);
    }
  }

  async function handleDeny(cap: string) {
    setLoading(true);
    try {
      await api.denyPermission(cap);
      setPermissions((prev) => prev.filter((p) => p.capability !== cap));
    } catch (err) {
      console.error("Failed to deny permission", err);
    } finally {
      setLoading(false);
    }
  }

  if (!open || permissions.length === 0) return null;

  return (
    <div className="permission-dialog-overlay">
      <div className="permission-dialog">
        <h2>ZEUS needs permission</h2>
        <p>
          ZEUS wants to perform automation actions on your system. Please grant
          or deny each capability below.
        </p>
        <div className="permission-list">
          {permissions.map((p) => (
            <div key={p.capability} className="permission-item">
              <div className="permission-info">
                <div className="permission-name">{p.capability}</div>
                <div className="permission-desc">{p.description}</div>
                {p.high_risk && (
                  <span className="permission-risk">HIGH RISK</span>
                )}
              </div>
              <div className="permission-actions">
                <button
                  className="perm-btn perm-deny"
                  onClick={() => handleDeny(p.capability)}
                  disabled={loading}
                >
                  Deny
                </button>
                <button
                  className="perm-btn perm-grant"
                  onClick={() => handleGrant(p.capability)}
                  disabled={loading}
                >
                  Grant
                </button>
              </div>
            </div>
          ))}
        </div>
        <div className="permission-footer">
          <button className="perm-btn perm-close" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
