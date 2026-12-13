import { useState, useRef, useEffect } from "react";
import { useVoiceRecorder } from "../hooks/useVoiceRecorder";
import { transcribeAudio } from "../services/api";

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
  const { start, stop, recording, error } = useVoiceRecorder();
  const [transcribing, setTranscribing] = useState(false);
  const [listening, setListening] = useState(false);

  useEffect(() => {
    const SR: any = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) return;
    (async () => {
      try { await navigator.mediaDevices.getUserMedia({ audio: true }); } catch {}
      const rec = new SR();
      rec.continuous = true;
      rec.interimResults = true;
      rec.lang = "en-US";
      rec.onresult = (e: any) => {
        for (let i = e.resultIndex; i < e.results.length; i++) {
          const t = e.results[i][0].transcript.trim();
          const lower = t.toLowerCase();
          if (lower.includes("zeus")) {
            const cmd = t.replace(/zeus/i, "").trim();
            if (cmd) {
              setText(cmd);
              if (e.results[i].isFinal && conversationId) {
                onSend(cmd);
                setText("");
              }
            }
          }
        }
      };
      rec.start();
      setListening(true);
    })();
    return () => { try { (window as any).__zeusRec?.stop(); } catch {} setListening(false); };
  }, [conversationId, onSend]);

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

  const handleMic = async () => {
    if (recording) {
      const blob = await stop();
      setTranscribing(true);
      try {
        const res = await transcribeAudio(blob);
        if (res.text) setText((prev) => (prev ? prev + " " : "") + res.text);
        else if (res.error) alert(res.error);
      } finally {
        setTranscribing(false);
      }
    } else {
      await start();
    }
  };

  return (
    <form className="input-bar" onSubmit={handleSubmit}>
      <input
        ref={inputRef}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="Message ZEUS... (say 'ZEUS ...')"
        disabled={loading || !conversationId || transcribing}
      />
      <button type="button" onClick={handleMic} disabled={loading || !conversationId || transcribing}>
        {recording ? "Stop" : transcribing ? "..." : "Mic"}
      </button>
      <button type="submit" disabled={loading || !conversationId || !text.trim()}>
        Send
      </button>
      {error && <span style={{ color: "red" }}>{error}</span>}
      {listening && <span style={{ color: "green" }}>Listening…</span>}
    </form>
  );
}
