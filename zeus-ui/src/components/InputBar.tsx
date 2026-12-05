import { useState } from "react";

export default function InputBar({
  conversationId,
  onSetId,
}: {
  conversationId: string | null;
  onSetId: (id: string | null) => void;
}) {
  const [text, setText] = useState("");
  const handleSend = (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;
    console.log("send", conversationId, text);
    setText("");
  };
  return (
    <form className="input-bar" onSubmit={handleSend}>
      <input
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Message ZEUS..."
      />
      <button type="submit">Send</button>
    </form>
  );
}
