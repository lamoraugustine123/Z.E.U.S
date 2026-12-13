import { useEffect, useRef } from "react";
import RichResponse from "./RichResponse";

function findScroller(el: HTMLElement): HTMLElement {
  let node: HTMLElement | null = el.closest(".chat-messages-scroll");
  while (node) {
    return node;
  }
  let parent = el.parentElement;
  while (parent) {
    const overflowY = window.getComputedStyle(parent).overflowY;
    if ((overflowY === "auto" || overflowY === "scroll") && parent.scrollHeight > parent.clientHeight) {
      return parent;
    }
    parent = parent.parentElement;
  }
  return el;
}

export default function MessageList({
  messages,
  loading,
}: {
  messages: any[];
  loading: boolean;
}) {
  const listRef = useRef<HTMLDivElement>(null);
  const scrollerRef = useRef<HTMLElement | null>(null);
  const stickToBottomRef = useRef(true);

  useEffect(() => {
    const list = listRef.current;
    if (!list) return;
    const scroller = findScroller(list);
    scrollerRef.current = scroller;

    const updateStick = () => {
      const { scrollTop, scrollHeight, clientHeight } = scroller;
      stickToBottomRef.current = scrollHeight - scrollTop - clientHeight < 120;
    };
    updateStick();
    scroller.addEventListener("scroll", updateStick, { passive: true });

    const scrollToBottom = () => {
      if (stickToBottomRef.current) {
        scroller.scrollTop = scroller.scrollHeight;
      }
    };
    const resizeObserver = new ResizeObserver(scrollToBottom);
    resizeObserver.observe(list);

    return () => {
      scroller.removeEventListener("scroll", updateStick);
      resizeObserver.disconnect();
    };
  }, []);

  useEffect(() => {
    const last = messages[messages.length - 1];
    if (last?.role === "user") {
      stickToBottomRef.current = true;
    }
    if (!stickToBottomRef.current) return;
    const frame = requestAnimationFrame(() => {
      const scroller = scrollerRef.current;
      if (scroller) {
        scroller.scrollTop = scroller.scrollHeight;
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [messages, loading]);

  const empty = !messages || messages.length === 0;

  return (
    <div className={`message-list${empty && !loading ? " empty" : ""}`} ref={listRef}>
      {(messages || []).map((m) => (
        <div key={m.id} className={`message ${m.role}`}>
          <div className="message-role">{m.role === "user" ? "You" : "ZEUS"}</div>
          <div className="message-content">
            {m.role === "assistant" ? (
              <RichResponse content={m.content} role={m.role} />
            ) : (
              <>
                {Array.isArray(m.metadata?.attachments) && m.metadata.attachments.length > 0 && (
                  <div className="message-attachments">
                    {m.metadata.attachments.map((att: any, idx: number) =>
                      att.kind === "image" && att.previewUrl ? (
                        <img key={idx} src={att.previewUrl} alt={att.name} className="message-attachment-img" />
                      ) : (
                        <span key={idx} className="message-attachment-file">
                          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                            <path d="M14 2v6h6" />
                          </svg>
                          {att.name}
                        </span>
                      )
                    )}
                  </div>
                )}
                {m.content}
              </>
            )}
          </div>
        </div>
      ))}
      {loading && (
        <div className="message assistant thinking-row">
          <div className="message-role">ZEUS</div>
          <div className="typing-indicator" aria-label="Thinking">
            <span />
            <span />
            <span />
          </div>
        </div>
      )}
      {empty && !loading && "No messages yet. Start the conversation."}
    </div>
  );
}
