import { useState, useEffect } from "react";
import ChatInterface from "./components/ChatInterface";
import Dashboard from "./components/Dashboard";
import SettingsPanel from "./components/SettingsPanel";
import SystemTray from "./components/SystemTray";
import PermissionDialog from "./components/PermissionDialog";
import { useZeusApi } from "./hooks/useZeusApi";

export default function App() {
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [permissionsOpen, setPermissionsOpen] = useState(false);
  const [view, setView] = useState<"chat" | "dashboard">("chat");
  const api = useZeusApi();

  useEffect(() => {
    // Check for pending permissions on startup
    async function checkPending() {
      try {
        const perms = await api.listPermissions();
        const pending = perms.filter(
          (p: any) => p.needs_prompt && !p.granted && p.high_risk
        );
        if (pending.length > 0) {
          setPermissionsOpen(true);
        }
      } catch (err) {
        console.error("Failed to check permissions", err);
      }
    }
    checkPending();
  }, []);

  return (
    <div className="app">
      <header className="app-header">
        <h1>ZEUS</h1>
        <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
          <button onClick={() => setView("chat")} className={view === "chat" ? "active" : ""}>Chat</button>
          <button onClick={() => setView("dashboard")} className={view === "dashboard" ? "active" : ""}>Dashboard</button>
          <button onClick={() => setPermissionsOpen(true)}>Permissions</button>
          <button onClick={() => setSettingsOpen(!settingsOpen)}>Settings</button>
        </div>
      </header>
      <main className="app-body">
        {view === "chat" && <ChatInterface />}
        {view === "dashboard" && <Dashboard />}
        {settingsOpen && <SettingsPanel onClose={() => setSettingsOpen(false)} />}
      </main>
      <PermissionDialog
        open={permissionsOpen}
        onClose={() => setPermissionsOpen(false)}
        onPermissionGranted={() => {
          // Re-check after granting
          api.listPermissions().then((perms: any) => {
            const stillPending = perms.filter(
              (p: any) => p.needs_prompt && !p.granted && p.high_risk
            );
            if (stillPending.length === 0) {
              setPermissionsOpen(false);
            }
          });
        }}
      />
      <SystemTray />
    </div>
  );
}
