import { useState, useEffect, useCallback } from "react";
import { useChatStore } from "./stores/chatStore";
import { useZeusApi } from "./hooks/useZeusApi";
import NeuralCore from "./components/NeuralCore";
import Reactor from "./components/Reactor";
import Galaxy from "./components/Galaxy";
import PermissionDialog from "./components/PermissionDialog";
import SystemTray from "./components/SystemTray";
import SettingsPanel from "./components/SettingsPanel";
import RotatingBackground from "./components/RotatingBackground";

type ReactorState = "idle" | "thinking" | "speaking";
type Panel = "galaxy" | null;
type HeaderView = "unified" | "chat" | "model";

export default function App() {
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [permissionsOpen, setPermissionsOpen] = useState(false);
  const [openPanel, setOpenPanel] = useState<Panel>("galaxy");
  const [headerView, setHeaderView] = useState<HeaderView>("unified");
  const [reactorState, setReactorState] = useState<ReactorState>("idle");
  const [audioLevel, setAudioLevel] = useState(0);
  const [selectedNote, setSelectedNote] = useState<{
    id: string;
    content: string;
    role: "user" | "assistant";
    timestamp: string;
  } | null>(null);
  const [activeModel, setActiveModel] = useState<string>("qwen3:1.7b");
  const [modelInfo, setModelInfo] = useState<{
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
  } | null>(null);
  const [tokenUsage, setTokenUsage] = useState<{
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
  } | null>(null);
  const api = useZeusApi();
  const {
    conversationId,
    setConversationId,
    messages,
    setMessages,
    loading,
    setLoading,
    addMessage,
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

  useEffect(() => {
    async function fetchModelInfo() {
      try {
        const models = await api.listModels();
        const model = models.find((m: any) => m.name === activeModel || m.model === activeModel);
        if (model) setModelInfo(model);
      } catch (err) {
        console.error("Failed to fetch model info", err);
      }
    }
    if (activeModel) fetchModelInfo();
  }, [api, activeModel]);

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
        if (res.model) setActiveModel(res.model);
        if (res.token_usage) setTokenUsage(res.token_usage);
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

  const handleNoteClick = useCallback((note: { id: string; content: string; role?: "user" | "assistant"; timestamp?: string }) => {
    setSelectedNote({
      id: note.id,
      content: note.content,
      role: note.role || "assistant",
      timestamp: note.timestamp || new Date().toISOString(),
    });
  }, []);

  const togglePanel = useCallback((panel: Panel) => {
    setOpenPanel((prev) => (prev === panel ? null : panel));
  }, []);

  return (
    <div className="zeus-app">
      <RotatingBackground />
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
            <button 
              className={`nav-btn ${headerView === "unified" ? "active" : ""}`}
              onClick={() => setHeaderView("unified")}
              data-view="unified"
              title="Unified View — NeuralCore, Reactor & Galaxy"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="3" y="3" width="7" height="7" rx="1" />
                <rect x="14" y="3" width="7" height="7" rx="1" />
                <rect x="3" y="14" width="7" height="7" rx="1" />
                <rect x="14" y="14" width="7" height="7" rx="1" />
              </svg>
              Unified
            </button>
            <button 
              className={`nav-btn ${headerView === "chat" ? "active" : ""}`}
              onClick={() => setHeaderView("chat")}
              data-view="chat"
              title="Chat View — Full-width conversation"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
              </svg>
              Chat
            </button>
            <button 
              className={`nav-btn ${headerView === "model" ? "active" : ""}`}
              onClick={() => setHeaderView("model")}
              data-view="model"
              title="Model Info — Active model details & capabilities"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="2" y="3" width="20" height="14" rx="2" />
                <path d="M8 21h8M12 17v4" />
              </svg>
              Model
            </button>
          </nav>
        </div>
        <div className="header-center">
          <span className="header-status" style={{ color: getStateColor(reactorState) }}>
            {reactorState.toUpperCase()}
          </span>
        </div>
        <div className="header-right">
          <button className="icon-btn" onClick={() => togglePanel("galaxy")} aria-label="Galaxy" title="Galaxy — 3D Notes & Knowledge (G)">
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
          <button className="icon-btn" onClick={() => setSettingsOpen(true)} aria-label="Settings" title="Settings — UI, Fonts, Background, Animations (S)">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="3" />
              <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
            </svg>
            <span className="btn-tooltip">Settings</span>
          </button>
          <button className="icon-btn" onClick={() => setPermissionsOpen(true)} aria-label="Permissions" title="Permissions — High-risk Capabilities (P)">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="2" y="6" width="20" height="12" rx="2" />
              <path d="M12 6v12M12 18v-6" />
            </svg>
            <span className="btn-tooltip">Permissions</span>
          </button>
        </div>
      </header>

      <main className="zeus-main">
        {/* LEFT: Neural Core + Chat */}
        <aside className="left-column" onClick={(e) => e.stopPropagation()}>
          <div className="neural-core-wrapper">
            <NeuralCore activeModel={activeModel} />
          </div>
          
          <div className="chat-wrapper">
            <section className="chat-section">
              <div className="chat-header">
                <h2>
                  {conversationId ? `Conversation #${conversationId}` : "ZEUS"}
                </h2>
                <div className="chat-actions" />
              </div>
              <div className="messages-container">
                <div className="message-list-wrapper">
                  {messages.map((m) => (
                    <div key={m.id} className={`message ${m.role}`}>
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
                  )                  )}
                  {loading && (
                    <div className="message assistant loading">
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
        </aside>

        {/* CENTER: Reactor */}
        <div className="center-column">
          <div className="reactor-center" role="status" aria-live="polite">
            <Reactor state={reactorState} audioLevel={audioLevel} />
          </div>
        </div>

        {/* RIGHT: Galaxy or Model Info */}
        {openPanel === "galaxy" && (
          <aside className="right-column galaxy-panel" onClick={(e) => e.stopPropagation()}>
            {headerView === "model" ? (
              <div className="model-info-panel-full">
                <div className="model-info-header">
                  <h3>ACTIVE MODEL</h3>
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
            ) : (
              <>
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
                  <Galaxy onNoteClick={handleNoteClick} />
                </div>
              </>
            )}
          </aside>
        )}

        {/* Godzilla Note Modal */}
        {selectedNote && (
          <div className="godzilla-modal-overlay" onClick={() => setSelectedNote(null)}>
            <div className="godzilla-modal" onClick={(e) => e.stopPropagation()}>
              <div className="godzilla-modal-header">
                <div className="godzilla-modal-role">
                  <span className={`godzilla-role-badge ${selectedNote.role}`}>
                    {selectedNote.role === "user" ? "◈ YOU" : "◆ ZEUS"}
                  </span>
                  <span className="godzilla-modal-time">
                    {new Date(selectedNote.timestamp).toLocaleString()}
                  </span>
                </div>
                <button className="godzilla-modal-close" onClick={() => setSelectedNote(null)}>
                  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                    <line x1="18" y1="6" x2="6" y2="18" />
                    <line x1="6" y1="6" x2="18" y2="18" />
                  </svg>
                </button>
              </div>
              <div className="godzilla-modal-content">
                <pre className="godzilla-modal-text">{selectedNote.content}</pre>
              </div>
              <div className="godzilla-modal-footer">
                <div className="godzilla-modal-actions">
                  <button className="godzilla-btn godzilla-btn-primary" onClick={() => navigator.clipboard.writeText(selectedNote.content)}>
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
                      <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
                    </svg>
                    Copy
                  </button>
                  <button className="godzilla-btn godzilla-btn-secondary" onClick={() => setSelectedNote(null)}>
                    Dismiss
                  </button>
                </div>
              </div>
            </div>
          </div>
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
      return "#ff4444";
    case "speaking":
      return "#ffd700";
  }
}