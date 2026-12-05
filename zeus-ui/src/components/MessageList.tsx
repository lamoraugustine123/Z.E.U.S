import { useEffect, useRef } from "react";

export default function MessageList({
  messages,
  loading,
}: {
  messages: any[];
  loading: boolean;
}) {
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const list = listRef.current;
    if (list) {
      list.scrollTop = list.scrollHeight;
    }
  }, [messages, loading]);

  if (loading) {
    return <div className="message-list" ref={listRef}>ZEUS is thinking...</div>;
  }
  if (!messages || messages.length === 0) {
    return (
      <div className="message-list empty" ref={listRef}>
        No messages yet. Start the conversation.
      </div>
    );
  }
  return (
    <div className="message-list" ref={listRef}>
      {messages.map((m) => (
        <div key={m.id} className={`message ${m.role}`}>
          <div className="message-role">{m.role === "user" ? "You" : "ZEUS"}</div>
          <div className="message-content">{m.content}</div>
        </div>
      ))}
    </div>
  );
}
