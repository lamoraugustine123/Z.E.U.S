import { useState, useEffect, useCallback } from "react";
import { useChatStore } from "./stores/chatStore";
import { useZeusApi } from "./hooks/useZeusApi";
import NeuralCore from "./components/NeuralCore";
import Reactor from "./components/Reactor";
import Galaxy from "./components/Galaxy";
import PermissionDialog from "./components/PermissionDialog";
import SystemTray from "./components/SystemTray";
import SettingsPanel from "./components/SettingsPanel";

type ReactorState = "idle" | "thinking" | "speaking";
type Panel = "neural" | "galaxy" | null;

export default function App() {
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [permissionsOpen, setPermissionsOpen] = useState(false);
  const [openPanel, setOpenPanel] = useState<Panel>("galaxy");
  const [reactorState, setReactorState] = useState<ReactorState>("idle");
  const [audioLevel, setAudioLevel] = useState(0);
  const [highlightedNote, setHighlightedNote] = useState<string | undefined>(undefined);
  const api = useZeusApi();
  const {
    conversationId,
    setConversationId,
    messages,
    setMessages,
    loading,
    setLoading,
    addMessage,
    clear,
  } = useChatStore();

  useEffect(() => {
    async function checkPending() {
      try {
        const perms = await api.listPermissions();
        const pending = perms.filter(
          (p: any) => p.needs_prompt && !p.granted && p.high_risk
        );
        if (pending.length > 0) setPermissionsOpen(true);
      } catch (err) {
        console.error("Failed to check permissions", err);
      }
    }
    checkPending();
  }, [api]);

  useEffect(() => {
    async function init() {
      try {
        const created = await api.createConversation("New Conversation");
        setConversationId(created.conversation_id);
        setMessages([]);
      } catch (err) {
        console.error("Failed to init chat", err);
      }
    }
    init();
  }, [api, setConversationId, setMessages]);

  const handleSend = useCallback(
    async (text: string) => {
      if (!conversationId) return;
      setLoading(true);
      setReactorState("thinking");
      try {
        const res: any = await api.sendMessage(text, conversationId);
        const now = new Date().toISOString();
        addMessage({ id: Date.now(), role: "user", content: text, timestamp: now });
        addMessage({
          id: Date.now() + 1,
          role: "assistant",
          content: res.message || "",
          timestamp: now,
          metadata: { model: res.model, tool_calls: res.tool_calls },
        });
        setReactorState("speaking");
        const interval = setInterval(() => setAudioLevel(Math.random() * 0.8 + 0.2), 50);
        setTimeout(() => {
          clearInterval(interval);
          setAudioLevel(0);
          setReactorState("idle");
        }, 2000);
      } catch (err) {
        console.error("Send failed", err);
        setReactorState("idle");
      } finally {
        setLoading(false);
      }
    },
    [conversationId, api, setLoading, addMessage]
  );

  const handleNewConversation = useCallback(async (title?: string) => {
    try {
      const created = await api.createConversation(title || "New Conversation");
      setConversationId(created.conversation_id);
      setMessages([]);
      clear();
    } catch (err) {
      console.error("Failed to create conversation", err);
    }
  }, [api, setConversationId, setMessages, clear]);

  const handleNoteClick = useCallback((note: { id: string; content: string }) => {
    setHighlightedNote(note.id);
    setTimeout(() => setHighlightedNote(undefined), 3000);
  }, []);

  const togglePanel = useCallback((panel: Panel) => {
    setOpenPanel((prev) => (prev === panel ? null : panel));
  }, []);

  return (
    <div className="zeus-app">
      <header className="zeus-header">
        <div className="header-left">
          <div className="zeus-logo">
            <svg viewBox="0 0 32 32" className="logo-icon">
              <defs>
                <linearGradient id="logoGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor="#00ffff" />
                  <stop offset="100%" stopColor="#7c3aed" />
                </linearGradient>
              </defs>
              <path
                d="M16 2 L28 10 V22 L16 30 L4 22 V10 Z"
                fill="url(#logoGrad)"
                stroke="#00ffff"
                strokeWidth="0.5"
              />
              <path
                d="M16 6 L24 12 V20 L16 26 L8 20 V12 Z"
                fill="none"
                stroke="url(#logoGrad)"
                strokeWidth="0.5"
                opacity="0.6"
              />
            </svg>
            <span className="logo-text">ZEUS</span>
            <span className="logo-sub">Zenith Engine Unified Synthesis</span>
          </div>
          <div className="header-divider" />
          <nav className="header-nav">
            <button className="nav-btn active" data-view="unified">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="3" y="3" width="7" height="7" rx="1" />
                <rect x="14" y="3" width="7" height="7" rx="1" />
                <rect x="3" y="14" width="7" height="7" rx="1" />
                <rect x="14" y="14" width="7" height="7" rx="1" />
              </svg>
              Unified
            </button>
            <button className="nav-btn" data-view="chat">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
              </svg>
              Chat
            </button>
            <button className="nav-btn" data-view="dashboard">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="3" y="3" width="7" height="9" rx="1" />
                <rect x="14" y="3" width="7" height="5" rx="1" />
                <rect x="14" y="12" width="7" height="9" rx="1" />
                <rect x="3" y="16" width="7" height="5" rx="1" />
              </svg>
              Dashboard
            </button>
          </nav>
        </div>
        <div className="header-center">
          <span className="header-status" style={{ color: getStateColor(reactorState) }}>
            {reactorState.toUpperCase()}
          </span>
        </div>
        <div className="header-right">
          <button className="icon-btn" onClick={() => togglePanel("neural")} aria-label="Neural Core">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M12 2a4 4 0 0 1 4 4v2a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V6a4 4 0 0 1 4-4h6z" />
              <path d="M12 18h6" />
              <path d="M12 14h6" />
              <path d="M12 10h6" />
              <path d="M12 6h6" />
            </svg>
            <span className="btn-tooltip">Neural Core</span>
          </button>
          <button className="icon-btn" onClick={() => togglePanel("galaxy")} aria-label="Galaxy">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="10" opacity="0.3" />
              <circle cx="12" cy="12" r="6" opacity="0.5" />
              <circle cx="12" cy="12" r="2" fill="currentColor" />
              <circle cx="8" cy="8" r="1" fill="currentColor" />
              <circle cx="16" cy="16" r="1" fill="currentColor" />
              <circle cx="16" cy="8" r="1" fill="currentColor" />
              <circle cx="8" cy="16" r="1" fill="currentColor" />
            </svg>
            <span className="btn-tooltip">Galaxy</span>
          </button>
          <button className="icon-btn" onClick={() => setSettingsOpen(true)} aria-label="Settings">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="3" />
              <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
            </svg>
            <span className="btn-tooltip">Settings</span>
          </button>
          <button className="icon-btn" onClick={() => setPermissionsOpen(true)} aria-label="Permissions">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="2" y="6" width="20" height="12" rx="2" />
              <path d="M12 6v12M12 18v-6" />
            </svg>
            <span className="btn-tooltip">Permissions</span>
          </button>
        </div>
      </header>

      <main className="zeus-main">
        {openPanel === "neural" && (
          <aside className="side-panel neural-panel" onClick={(e) => e.stopPropagation()}>
            <div className="panel-header">
              <h3>NEURAL CORE</h3>
              <button className="panel-close" onClick={() => setOpenPanel(null)}>
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <line x1="18" y1="6" x2="6" y2="18" />
                  <line x1="6" y1="6" x2="18" y2="18" />
                </svg>
              </button>
            </div>
            <div className="panel-content">
              <NeuralCore />
            </div>
          </aside>
        )}

        <div className="main-content">
          <section className="chat-section">
            <div className="chat-header">
              <h2>
                {conversationId ? `Conversation #${conversationId}` : "ZEUS"}
              </h2>
              <div className="chat-actions">
                <button className="action-btn" onClick={() => handleNewConversation()}>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <line x1="12" y1="5" x2="12" y2="19" />
                    <line x1="5" y1="12" x2="19" y2="12" />
                  </svg>
                  New
                </button>
              </div>
            </div>
            <div className="messages-container">
              <div className="message-list-wrapper">
                {messages.map((m) => (
                  <div key={m.id} className={`message ${m.role}`}>
                    <div className="message-avatar">
                      {m.role === "user" ? (
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                          <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
                          <circle cx="12" cy="7" r="4" />
                        </svg>
                      ) : (
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                          <path d="M12 2a4 4 0 0 1 4 4v2a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V6a4 4 0 0 1 4-4h6z" />
                        </svg>
                      )}
                    </div>
                    <div className="message-bubble">
                      <div className="message-content">{m.content}</div>
                      {m.metadata && (
                        <div className="message-meta">
                          <span className="meta-model">
                            <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                              <rect x="2" y="3" width="20" height="14" rx="2" />
                              <path d="M8 21h8M12 17v4" />
                            </svg>
                            {m.metadata.model}
                          </span>
                          {m.metadata.tool_calls && m.metadata.tool_calls.length > 0 && (
                            <span className="meta-tools">
                              <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                                <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z" />
                              </svg>
                              {m.metadata.tool_calls.length} tool{ m.metadata.tool_calls.length > 1 ? "s" : "" }
                            </span>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                )                )}
                {loading && (
                  <div className="message assistant loading">
                    <div className="message-avatar">
                      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                        <path d="M12 2a4 4 0 0 1 4 4v2a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V6a4 4 0 0 1 4-4h6z" />
                      </svg>
                    </div>
                    <div className="message-bubble typing">
                      <div className="typing-indicator">
                        <span></span>
                        <span></span>
                        <span></span>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </div>

            <div className="reactor-center" role="status" aria-live="polite">
              <Reactor state={reactorState} audioLevel={audioLevel} />
            </div>

            <form className="input-form" onSubmit={(e) => { e.preventDefault(); }}>
              <div className="input-wrapper">
                <input
                  type="text"
                  placeholder="Message ZEUS..."
                  disabled={loading || !conversationId}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      const text = e.currentTarget.value.trim();
                      if (text) handleSend(text);
                      e.currentTarget.value = "";
                    }
                  }}
                  autoFocus
                />
                <button
                  type="submit"
                  disabled={loading || !conversationId}
                  className="send-btn"
                  aria-label="Send"
                >
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <line x1="22" y1="2" x2="11" y2="13" />
                    <polygon points="22 2 15 22 11 13 2 9 22 2" />
                  </svg>
                </button>
              </div>
            </form>
          </section>
        </div>

        {openPanel === "galaxy" && (
          <aside className="side-panel galaxy-panel" onClick={(e) => e.stopPropagation()}>
            <div className="panel-header">
              <h3>GALAXY</h3>
              <button className="panel-close" onClick={() => setOpenPanel(null)}>
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <line x1="18" y1="6" x2="6" y2="18" />
                  <line x1="6" y1="6" x2="18" y2="18" />
                </svg>
              </button>
            </div>
            <div className="panel-content">
              <Galaxy highlightedNoteId={highlightedNote} onNoteClick={handleNoteClick} />
            </div>
          </aside>
        )}
      </main>

      <PermissionDialog
        open={permissionsOpen}
        onClose={() => setPermissionsOpen(false)}
        onPermissionGranted={() => {
          api.listPermissions().then((perms: any) => {
            const stillPending = perms.filter(
              (p: any) => p.needs_prompt && !p.granted && p.high_risk
            );
            if (stillPending.length === 0) setPermissionsOpen(false);
          });
        }}
      />
      {settingsOpen && <SettingsPanel onClose={() => setSettingsOpen(false)} />}
      <SystemTray />
    </div>
  );
}

function getStateColor(state: ReactorState): string {
  switch (state) {
    case "idle":
      return "#00ffff";
    case "thinking":
      return "#ffd700";
    case "speaking":
      return "#ff4444";
  }
}