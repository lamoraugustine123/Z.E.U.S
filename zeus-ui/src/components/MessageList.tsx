import { useEffect, useRef } from "react";

export default function MessageList({
  messages,
  loading,
}: {
  messages: any[];
  loading: boolean;
}) {
  const listRef = useRef<HTMLDivElement>(null);
  const isNearBottomRef = useRef(true);

  useEffect(() => {
    const list = listRef.current;
    if (list) {
      // Only auto-scroll if user was already near bottom (within 100px)
      if (isNearBottomRef.current) {
        list.scrollTop = list.scrollHeight;
      }
    }
  }, [messages, loading]);

  const handleScroll = () => {
    const list = listRef.current;
    if (!list) return;
    const { scrollTop, scrollHeight, clientHeight } = list;
    isNearBottomRef.current = scrollHeight - scrollTop - clientHeight < 100;
  };

  if (loading) {
    return <div className="message-list" ref={listRef} onScroll={handleScroll}>ZEUS is thinking...</div>;
  }
  if (!messages || messages.length === 0) {
    return (
      <div className="message-list empty" ref={listRef} onScroll={handleScroll}>
        No messages yet. Start the conversation.
      </div>
    );
  }
  return (
    <div className="message-list" ref={listRef} onScroll={handleScroll}>
      {messages.map((m) => (
        <div key={m.id} className={`message ${m.role}`}>
          <div className="message-role">{m.role === "user" ? "You" : "ZEUS"}</div>
          <div className="message-content">{m.content}</div>
        </div>
      ))}
    </div>
  );
}
