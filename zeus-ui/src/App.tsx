import { useState } from "react";
import ChatInterface from "./components/ChatInterface";
import SettingsPanel from "./components/SettingsPanel";
import SystemTray from "./components/SystemTray";

export default function App() {
  const [settingsOpen, setSettingsOpen] = useState(false);
  return (
    <div className="app">
      <header className="app-header">
        <h1>ZEUS</h1>
        <button onClick={() => setSettingsOpen(!settingsOpen)}>Settings</button>
      </header>
      <main className="app-body">
        <ChatInterface />
        {settingsOpen && <SettingsPanel onClose={() => setSettingsOpen(false)} />}
      </main>
      <SystemTray />
    </div>
  );
}
