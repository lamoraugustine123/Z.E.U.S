import { useState, useEffect } from "react";
import MessageList from "./MessageList";
import InputBar from "./InputBar";
import { useChatStore } from "../stores/chatStore";
import { useZeusApi } from "../hooks/useZeusApi";
import { useAudioPlayer } from "../hooks/useAudioPlayer";

export default function ChatInterface() {
  const { conversationId, setConversationId, messages, setMessages, loading, setLoading } =
    useChatStore();
  const { sendMessage, createConversation } = useZeusApi();
  const { play } = useAudioPlayer();
  const [newTitle, setNewTitle] = useState("");
  const speak = async (text: string) => {
    try {
      const res = await fetch(`http://127.0.0.1:8765/api/v1/tts/synthesize?text=${encodeURIComponent(text)}`, { method: "POST" });
      const buf = await res.arrayBuffer();
      await play(buf);
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    async function init() {
      try {
       const created = await createConversation("New Conversation");
       setConversationId(created.conversation_id);
       setMessages([]);
       try {
         const provider = localStorage.getItem("zeus-model-provider") || "local";
         const res: any = await sendMessage("Hello", created.conversation_id, provider);
         const now = new Date().toISOString();
          setMessages([
            { id: Date.now(), role: "assistant", content: res.message || "Hello!", timestamp: now, metadata: { model: res.model, provider: res.provider, tool_calls: res.tool_calls } },
          ]);
       speak(res.message || "");
          speak(res.message || "Hello!");
       } catch {}
      } catch (err) {
        console.error("Failed to init chat", err);
      }
    }
    init();
  }, []);

  const handleSend = async (text: string) => {
    if (!conversationId) return;
    setLoading(true);
    try {
      const provider = localStorage.getItem("zeus-model-provider") || "local";
      const res: any = await sendMessage(text, conversationId, provider);
      const now = new Date().toISOString();
      // Clear previous messages and add only current Q&A
      setMessages([
        { id: Date.now(), role: "user", content: text, timestamp: now },
        {
          id: Date.now() + 1,
          role: "assistant",
          content: res.message || "",
          timestamp: now,
          metadata: { model: res.model, provider: res.provider, tool_calls: res.tool_calls },
        },
      ]);
    } catch (err) {
      console.error("Send failed", err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="chat-interface">
      <aside className="chat-sidebar">
        <h2>ZEUS</h2>
        <div style={{ marginBottom: 12 }}>
          <input
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            placeholder="New conversation title"
            className="sidebar-input"
          />
          <button
            className="sidebar-button"
            onClick={async () => {
              const created = await createConversation(newTitle || "New Conversation");
              setConversationId(created.conversation_id);
              setMessages([]);
              setNewTitle("");
            }}
          >
            New Conversation
          </button>
        </div>
      </aside>
      <section className="chat-messages">
        <MessageList messages={messages} loading={loading} />
      </section>
      <InputBar conversationId={conversationId} onSend={handleSend} loading={loading} />
    </div>
  );
}
