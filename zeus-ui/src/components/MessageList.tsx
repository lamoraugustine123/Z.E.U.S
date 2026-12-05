export default function MessageList({
  messages,
  loading,
}: {
  messages: any[];
  loading: boolean;
}) {
  if (loading) {
    return <div className="message-list">ZEUS is thinking...</div>;
  }
  if (!messages || messages.length === 0) {
    return <div className="message-list empty">No messages yet. Start the conversation.</div>;
  }
  return (
    <div className="message-list">
      {messages.map((m) => (
        <div key={m.id} className={`message ${m.role}`}>
          <div className="message-role">{m.role === "user" ? "You" : "ZEUS"}</div>
          <div className="message-content">{m.content}</div>
        </div>
      ))}
    </div>
  );
}
