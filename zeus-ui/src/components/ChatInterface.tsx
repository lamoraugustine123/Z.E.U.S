import { useState } from "react";
import MessageList from "./MessageList";
import InputBar from "./InputBar";

export default function ChatInterface() {
  const [conversationId, setConversationId] = useState<string | null>(null);
  return (
    <div className="chat-interface">
      <aside className="chat-sidebar">
        <h2>Conversations</h2>
        <button>New Conversation</button>
      </aside>
      <section className="chat-messages">
        <MessageList conversationId={conversationId} />
      </section>
      <InputBar conversationId={conversationId} onSetId={setConversationId} />
    </div>
  );
}
