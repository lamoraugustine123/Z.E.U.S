import { useState, useRef } from "react";

export default function InputBar({
  conversationId,
  onSend,
  loading,
}: {
  conversationId: number | null;
  onSend: (text: string) => void | Promise<void>;
  loading: boolean;
}) {
  const [text, setText] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim() || !conversationId) return;
    onSend(text);
    setText("");
    inputRef.current?.focus();
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e as unknown as React.FormEvent);
    }
  };

  return (
    <form className="input-bar" onSubmit={handleSubmit}>
      <input
        ref={inputRef}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="Message ZEUS..."
        disabled={loading || !conversationId}
      />
      <button type="submit" disabled={loading || !conversationId || !text.trim()}>
        Send
      </button>
    </form>
  );
}
