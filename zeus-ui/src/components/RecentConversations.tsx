import { useEffect, useState } from "react";
import { useZeusApi } from "../hooks/useZeusApi";

export interface ConversationSummary {
  id: number;
  title: string;
  topic?: string | null;
  message_count?: number;
  created_at?: string;
  updated_at?: string;
}

interface RecentConversationsProps {
  currentId: number | null;
  onClose: () => void;
  onSelect: (conv: ConversationSummary) => void;
}

export default function RecentConversations({ currentId, onClose, onSelect }: RecentConversationsProps) {
  const api = useZeusApi();
  const [conversations, setConversations] = useState<ConversationSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        const data = await api.listConversations();
        if (mounted) setConversations(data || []);
      } catch (err) {
        if (mounted) setError("Failed to load recent conversations");
        console.error(err);
      }
    })();
    return () => { mounted = false; };
  }, [api]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="recent-overlay" onClick={onClose}>
      <div className="recent-popup" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Recent conversations">
        <div className="recent-header">
          <h3>Recent conversations</h3>
          <button className="panel-close" onClick={onClose} aria-label="Close">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>
        <div className="recent-list">
          {error && <div className="recent-empty">{error}</div>}
          {!error && conversations === null && <div className="recent-empty">Loading conversations…</div>}
          {!error && conversations !== null && conversations.length === 0 && (
            <div className="recent-empty">No conversations yet — start a new one</div>
          )}
          {conversations?.filter((c) => (c.message_count ?? 1) > 0).map((conv) => {
            const isGeneric = !conv.title || /^(new conversation|untitled)$/i.test(conv.title.trim());
            const heading = isGeneric ? (conv.topic || conv.title || `Conversation #${conv.id}`) : conv.title;
            const snippet = !isGeneric && conv.topic && conv.topic.trim() !== conv.title.trim() ? conv.topic : null;
            const isCurrent = conv.id === currentId;
            return (
              <button
                key={conv.id}
                className={`recent-item${isCurrent ? " current" : ""}`}
                onClick={() => onSelect(conv)}
              >
                <span className="recent-topic">{heading}</span>
                {snippet && <span className="recent-snippet">{snippet}</span>}
                <span className="recent-meta">
                  {conv.updated_at && (
                    <span className="recent-time">
                      {new Date(conv.updated_at.replace(" ", "T")).toLocaleString([], {
                        month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
                      })}
                    </span>
                  )}
                  {typeof conv.message_count === "number" && (
                    <span className="recent-count">{conv.message_count} msg</span>
                  )}
                  {isCurrent && <span className="recent-badge">OPEN</span>}
                </span>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
