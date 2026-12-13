import { useState, useEffect, useCallback } from "react";
import { useChatStore } from "./stores/chatStore";
import { useZeusApi } from "./hooks/useZeusApi";
import Galaxy from "./components/Galaxy";
import GalaxyStream from "./components/GalaxyStream";
import RecentConversations, { ConversationSummary } from "./components/RecentConversations";
import PermissionPrompt from "./components/PermissionPrompt";
import SettingsPanel from "./components/SettingsPanel";
import ChatFullScreen from "./components/ChatFullScreen";
import ModelFullScreen from "./components/ModelFullScreen";
import SystemStatusFullScreen from "./components/SystemStatusFullScreen";
import ImagesPanelFullScreen from "./components/ImagesPanelFullScreen";
import { useGalaxyStore, messageToNote } from "./stores/galaxyStore";
import type { AttachmentPayload } from "./types/attachment";

type ReactorState = "idle" | "thinking" | "speaking";
type HeaderView = "chat" | "model" | "status" | "images" | "galaxy";
type Mood = "text" | "voice";

interface QueuedMessage {
  id: string;
  text: string;
  fullText?: string;
  attachments?: AttachmentPayload[];
  timestamp: string;
}

interface PendingPermissionInfo {
  capability: string;
  description: string;
  highRisk: boolean;
  previouslyDenied: boolean;
}

/** Find a pending permission in a /chat response: top-level fields (current
 * backend) or nested in tool-call results (handlers that self-check). */
function extractPendingPermission(res: any): PendingPermissionInfo | null {
  if (!res || typeof res !== "object") return null;
  if (res.needs_prompt && res.capability) {
    return {
      capability: res.capability,
      description: res.description || `ZEUS needs permission to use ${res.capability}.`,
      highRisk: !!res.high_risk,
      previouslyDenied: !!res.previously_denied,
    };
  }
  const calls = res.tool_calls || res.tool_calls_executed || [];
  for (const call of calls) {
    const r = call?.result;
    if (r?.needs_prompt && r?.capability) {
      return {
        capability: r.capability,
        description: r.description || `ZEUS needs permission to use ${r.capability}.`,
        highRisk: !!r.high_risk,
        previouslyDenied: !!r.previously_denied,
      };
    }
  }
  return null;
}

const FOCUS_VIEW_TITLES: Record<HeaderView, string> = {
  chat: "Chat",
  model: "Model",
  status: "System status",
  images: "Images",
  galaxy: "Notes",
};

function loadPersistedFocusView(): HeaderView {
  try {
    const fv = localStorage.getItem("zeus-focus-view");
    if (fv === "chat" || fv === "model" || fv === "status" || fv === "images" || fv === "galaxy") {
      return fv;
    }
  } catch {}
  return "chat";
}

export default function App() {
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [recentOpen, setRecentOpen] = useState(false);
  const [focusView, setFocusView] = useState<HeaderView>(() => loadPersistedFocusView());
  const [mood, setMood] = useState<Mood>("text");
  const [reactorState, setReactorState] = useState<ReactorState>("idle");
  const [selectedNote, setSelectedNote] = useState<{
    id: string;
    content: string;
    role: "user" | "assistant";
    timestamp: string;
  } | null>(null);
  const [activeModel, setActiveModel] = useState<string>("openai/gpt-4o-mini");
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
  const [messageQueue, setMessageQueue] = useState<QueuedMessage[]>([]);
  const [isProcessingQueue, setIsProcessingQueue] = useState(false);
  const [permissionPrompt, setPermissionPrompt] = useState<{
    open: boolean;
    capability: string;
    description: string;
    highRisk: boolean;
    previouslyDenied: boolean;
    resolve: (granted: boolean) => void;
  } | null>(null);
  const api = useZeusApi();
  const {
    conversationId,
    setConversationId,
    messages,
    setMessages,
    addMessage,
  } = useChatStore();

  useEffect(() => {
    const visible = messages.filter((m) => m.role === "user" || m.role === "assistant");
    const existingIds = new Set(useGalaxyStore.getState().notes.map((n) => n.id));
    visible.forEach((m, i) => {
      const note = messageToNote(m, i);
      if (!existingIds.has(note.id)) useGalaxyStore.getState().addNote(note);
    });
  }, [messages]);

  useEffect(() => {
    try {
      localStorage.setItem("zeus-focus-view", focusView);
      localStorage.removeItem("zeus-view-mode");
    } catch {}
  }, [focusView]);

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

  const processQueue = useCallback(async () => {
    if (isProcessingQueue || messageQueue.length === 0 || !conversationId) return;

    setIsProcessingQueue(true);
    setReactorState("thinking");

    const nextMessage = messageQueue[0];
    const addExchange = (res: any, assistantContent: string) => {
      const now = new Date().toISOString();
      addMessage({
        id: Date.now(),
        role: "user",
        content: nextMessage.text,
        timestamp: now,
        metadata: nextMessage.attachments?.length
          ? {
              attachments: nextMessage.attachments.map((a) => ({
                name: a.name,
                type: a.type,
                size: a.size,
                kind: a.kind,
                previewUrl: a.kind === "image" ? a.dataUrl : undefined,
              })),
            }
          : undefined,
      });
      addMessage({
        id: Date.now() + 1,
        role: "assistant",
        content: assistantContent,
        timestamp: now,
        metadata: { model: res?.model, tool_calls: res?.tool_calls },
      });
      if (res?.model) setActiveModel(res.model);
      if (res?.token_usage && Object.keys(res.token_usage).length > 0) setTokenUsage(res.token_usage);
    };

    const askPermission = (pending: PendingPermissionInfo) =>
      new Promise<boolean>((resolve) => {
        setPermissionPrompt({
          open: true,
          capability: pending.capability,
          description: pending.description,
          highRisk: pending.highRisk,
          previouslyDenied: pending.previouslyDenied,
          resolve,
        });
      });

    try {
      let res: any = await api.sendMessage(nextMessage.fullText ?? nextMessage.text, conversationId, undefined, activeModel, { attachments: nextMessage.attachments });
      let pending = extractPendingPermission(res);
      let prompts = 0;

      // A granted capability may unlock a chained one (e.g. write, then
      // open) — prompt again for each, but never loop forever.
      while (pending && prompts < 3) {
        prompts++;
        const granted = await askPermission(pending);
        if (!granted) {
          addExchange(
            res,
            `Permission denied for ${pending.capability} — I didn't do that. You can allow it anytime in Settings → Permissions.`
          );
          res = null;
          pending = null;
          break;
        }
        res = await api.sendMessage(nextMessage.fullText ?? nextMessage.text, conversationId, undefined, activeModel, { alreadySaved: true, attachments: nextMessage.attachments });
        pending = extractPendingPermission(res);
      }

      if (pending) {
        addExchange(
          res,
          `ZEUS still needs permission for ${pending.capability} to finish that. You can review it in Settings → Permissions.`
        );
      } else if (res) {
        addExchange(res, res.message || "");
      }
    } catch (err: any) {
      console.error("Send failed", err);
      const pending = extractPendingPermission(err?.response?.data ?? err?.data);
      if (pending) {
        const granted = await askPermission(pending);
        if (granted) {
          try {
            const retryRes: any = await api.sendMessage(nextMessage.fullText ?? nextMessage.text, conversationId, undefined, activeModel, { alreadySaved: true, attachments: nextMessage.attachments });
            addExchange(retryRes, retryRes.message || "");
          } catch (retryErr) {
            console.error("Retry failed", retryErr);
            addExchange(null, "ZEUS was granted permission but the retry failed. Please try sending that again.");
          }
        } else {
          addExchange(
            null,
            `Permission denied for ${pending.capability} — I didn't do that. You can allow it anytime in Settings → Permissions.`
          );
        }
      } else {
        addExchange(null, `I couldn't reach the backend just now (${err?.message || "network error"}). Please try again.`);
      }
    } finally {
      setMessageQueue(prev => prev.slice(1));
      setIsProcessingQueue(false);
    }

    setReactorState("speaking");
    setTimeout(() => {
      setReactorState("idle");
    }, 2000);
  }, [messageQueue, isProcessingQueue, conversationId, api, addMessage, setActiveModel, setTokenUsage]);

  // Process queue when it changes
  useEffect(() => {
    if (messageQueue.length > 0 && !isProcessingQueue && conversationId) {
      processQueue();
    }
  }, [messageQueue, isProcessingQueue, conversationId, processQueue]);

  const handleSend = useCallback(
    (text: string, fullText?: string, attachments?: AttachmentPayload[]) => {
      if (!conversationId) return;
      const newMessage: QueuedMessage = {
        id: Date.now().toString(),
        text,
        fullText: fullText ?? text,
        attachments,
        timestamp: new Date().toISOString(),
      };
      setMessageQueue(prev => [...prev, newMessage]);
    },
    [conversationId]
  );

  const cancelCurrent = useCallback(() => {
    // Clear the queue and stop processing
    setMessageQueue([]);
    setIsProcessingQueue(false);
    setReactorState("idle");
  }, []);

  const handleNoteClick = useCallback((note: { id: string; content: string; role?: "user" | "assistant"; timestamp?: string }) => {
    setSelectedNote({
      id: note.id,
      content: note.content,
      role: note.role || "assistant",
      timestamp: note.timestamp || new Date().toISOString(),
    });
  }, []);

  const handleSelectConversation = useCallback(async (conv: ConversationSummary) => {
    setRecentOpen(false);
    if (conv.id === conversationId) return;
    try {
      const rows: any[] = await api.getMessages(conv.id);
      const loaded = (rows || []).map((r: any) => {
        let metadata: any = undefined;
        if (r.metadata) {
          try { metadata = typeof r.metadata === "string" ? JSON.parse(r.metadata) : r.metadata; }
          catch { metadata = undefined; }
        }
        return {
          id: r.id,
          role: r.role,
          content: r.content,
          timestamp: r.timestamp ? String(r.timestamp).replace(" ", "T") : new Date().toISOString(),
          metadata,
        };
      });
      useGalaxyStore.getState().clear();
      setConversationId(conv.id);
      setMessages(loaded);
      const lastAssistant = [...loaded].reverse().find((m: any) => m.role === "assistant" && m.metadata?.model);
      if (lastAssistant?.metadata?.model) setActiveModel(lastAssistant.metadata.model);
    } catch (err) {
      console.error("Failed to load conversation", err);
    }
  }, [api, conversationId, setConversationId, setMessages]);

  const handleNavView = useCallback((view: HeaderView) => {
    setFocusView(view);
  }, []);

  return (
    <div className="zeus-app">
      <header className="zeus-header">
        <div className="header-left">
          <div className="zeus-logo">
            <svg viewBox="0 0 24 24" className="logo-icon" aria-hidden="true">
              <path d="M13 2 4.5 13.5H11L9.8 22 19.5 10H13L13 2Z" fill="currentColor" />
            </svg>
            <span className="logo-text">ZEUS</span>
          </div>
        </div>
        <div className="header-center">
          <nav className="header-nav">
            <button 
              className={`nav-btn ${focusView === "chat" ? "active" : ""}`}
              onClick={() => handleNavView("chat")}
              data-view="chat"
              title="Chat"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
              </svg>
              Chat
            </button>
            <button 
              className={`nav-btn ${focusView === "model" ? "active" : ""}`}
              onClick={() => handleNavView("model")}
              data-view="model"
              title="Model"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="2" y="3" width="20" height="14" rx="2" />
                <path d="M8 21h8M12 17v4" />
              </svg>
              Model
            </button>
            <button
              className={`nav-btn ${focusView === "status" ? "active" : ""}`}
              onClick={() => handleNavView("status")}
              data-view="status"
              title="System status"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M22 12h-4l-3 9L9 3l-3 9H2" />
              </svg>
              Status
            </button>
            <button
              className={`nav-btn ${focusView === "images" ? "active" : ""}`}
              onClick={() => handleNavView("images")}
              data-view="images"
              title="Images"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="3" y="3" width="18" height="18" rx="2" />
                <circle cx="9" cy="9" r="2" />
                <path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21" />
              </svg>
              Images
            </button>
            <div className="header-divider" />
            <button className={`nav-btn ${mood === "voice" ? "active" : ""}`} onClick={() => setMood("voice")}>Voice</button>
          </nav>
        </div>
        <div className="header-right">
          <span className="header-status" style={{ color: getStateColor(reactorState) }}>
            {reactorState === "idle" ? "Ready" : reactorState === "thinking" ? "Thinking" : "Speaking"}
          </span>
          <button
            className={`icon-btn ${focusView === "galaxy" ? "active" : ""}`}
            onClick={() => setFocusView("galaxy")}
            aria-label="Notes"
            title="Notes"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="10" opacity="0.3" />
              <circle cx="12" cy="12" r="6" opacity="0.5" />
              <circle cx="12" cy="12" r="2" fill="currentColor" />
              <circle cx="8" cy="8" r="1" fill="currentColor" />
              <circle cx="16" cy="16" r="1" fill="currentColor" />
              <circle cx="16" cy="8" r="1" fill="currentColor" />
              <circle cx="8" cy="16" r="1" fill="currentColor" />
            </svg>
            <span className="btn-tooltip">Notes</span>
          </button>
          <button className="recent-btn recent-header-btn" onClick={() => setRecentOpen(true)}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <circle cx="12" cy="12" r="9" />
              <path d="M12 7v5l3 2" />
            </svg>
            Recent
          </button>
          <button className="icon-btn" onClick={() => setSettingsOpen(true)} aria-label="Settings" title="Settings">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="3" />
              <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
            </svg>
            <span className="btn-tooltip">Settings</span>
          </button>
        </div>
      </header>

      <div className="focus-view">
        <div className="focus-view-header">
          <span className="focus-view-title">{FOCUS_VIEW_TITLES[focusView]}</span>
        </div>
        {focusView === "chat" && (
          <ChatFullScreen
            conversationId={conversationId}
            isProcessingQueue={isProcessingQueue}
            queuedCount={messageQueue.length > 1 ? messageQueue.length - 1 : 0}
            onSend={handleSend}
            onCancel={cancelCurrent}
          />
        )}
        {focusView === "model" && <ModelFullScreen modelInfo={modelInfo} tokenUsage={tokenUsage} />}
        {focusView === "status" && <SystemStatusFullScreen />}
        {focusView === "images" && <ImagesPanelFullScreen />}
        {focusView === "galaxy" && (
          <div className="focus-view-panel galaxy-focus">
            <div className="galaxy-map-slot">
              <Galaxy onNoteClick={handleNoteClick} />
            </div>
            <GalaxyStream onNoteClick={handleNoteClick} onClose={() => setFocusView("chat")} />
          </div>
        )}
      </div>

      {/* Recent Conversations Popup */}
      {recentOpen && (
        <RecentConversations
          currentId={conversationId}
          onClose={() => setRecentOpen(false)}
          onSelect={handleSelectConversation}
        />
      )}

      {/* Godzilla Note Modal */}
      {selectedNote && (
        <div className="godzilla-modal-overlay" onClick={() => setSelectedNote(null)}>
          <div className="godzilla-modal" onClick={(e) => e.stopPropagation()}>
            <div className="godzilla-modal-header">
              <div className="godzilla-modal-role">
                <span className={`godzilla-role-badge ${selectedNote.role}`}>
                  {selectedNote.role === "user" ? "You" : "ZEUS"}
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
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      <PermissionPrompt
        open={permissionPrompt?.open ?? false}
        onClose={() => {
          permissionPrompt?.resolve(false);
          setPermissionPrompt(null);
        }}
        capability={permissionPrompt?.capability ?? ""}
        description={permissionPrompt?.description ?? ""}
        highRisk={permissionPrompt?.highRisk ?? false}
        previouslyDenied={permissionPrompt?.previouslyDenied ?? false}
        onGrant={() => {
          permissionPrompt?.resolve(true);
          setPermissionPrompt(null);
        }}
        onDeny={() => {
          permissionPrompt?.resolve(false);
          setPermissionPrompt(null);
        }}
        loading={false}
      />
      {settingsOpen && <SettingsPanel onClose={() => setSettingsOpen(false)} />}
    </div>
  );
}

function getStateColor(state: ReactorState): string {
  switch (state) {
    case "idle":
      return "var(--accent-green)";
    case "thinking":
      return "var(--accent-gold)";
    case "speaking":
      return "var(--accent-purple)";
  }
}