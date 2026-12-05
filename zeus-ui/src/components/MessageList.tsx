export default function MessageList({ conversationId }: { conversationId: string | null }) {
  return (
    <div className="message-list">
      {conversationId ? (
        <p>Conversation {conversationId}</p>
      ) : (
        <p>Select a conversation to begin.</p>
      )}
    </div>
  );
}
