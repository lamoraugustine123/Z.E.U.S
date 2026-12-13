import { useRef, useState } from "react";
import ModelSelector from "./ModelSelector";
import type { AttachmentPayload } from "../types/attachment";

interface ChatInputFormProps {
  conversationId: number | null;
  isProcessingQueue: boolean;
  onSend: (displayText: string, fullText: string, attachments: AttachmentPayload[]) => void;
  onCancel: () => void;
}

interface PendingAttachment extends AttachmentPayload {
  id: string;
  previewUrl?: string;
}

const MAX_FILES = 5;
const MAX_FILE_BYTES = 10 * 1024 * 1024;
const MAX_IMAGE_BYTES = 6 * 1024 * 1024;
const MAX_TEXT_CHARS = 100000;

const TEXT_EXTENSIONS = new Set([
  "txt", "md", "markdown", "json", "csv", "log", "ts", "tsx", "js", "jsx", "mjs",
  "py", "css", "html", "htm", "xml", "yaml", "yml", "toml", "ini", "sh", "sql",
  "java", "go", "rs", "c", "h", "cpp", "hpp", "rb", "php", "swift", "kt", "scala",
  "pl", "r", "lua", "vue", "svelte", "env",
]);

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function extensionOf(name: string): string {
  const idx = name.lastIndexOf(".");
  return idx >= 0 ? name.slice(idx + 1).toLowerCase() : "";
}

function readAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("read failed"));
    reader.readAsDataURL(file);
  });
}

export default function ChatInputForm({ conversationId, isProcessingQueue, onSend, onCancel }: ChatInputFormProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [attachments, setAttachments] = useState<PendingAttachment[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  async function addFiles(fileList: FileList | File[]) {
    const files = Array.from(fileList);
    if (files.length === 0) return;
    const accepted: PendingAttachment[] = [];
    let error: string | null = null;

    for (const file of files) {
      if (attachments.length + accepted.length >= MAX_FILES) {
        error = `You can attach up to ${MAX_FILES} files per message.`;
        break;
      }
      const isImage = file.type.startsWith("image/");
      const maxBytes = isImage ? MAX_IMAGE_BYTES : MAX_FILE_BYTES;
      if (file.size > maxBytes) {
        error = `${file.name} is too large (max ${formatSize(maxBytes)}).`;
        continue;
      }
      const ext = extensionOf(file.name);
      const isTextLike = file.type.startsWith("text/") || file.type === "application/json" || TEXT_EXTENSIONS.has(ext);
      const base: PendingAttachment = {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`,
        name: file.name,
        type: file.type || "application/octet-stream",
        size: file.size,
        kind: isImage ? "image" : isTextLike ? "text" : "file",
      };
      try {
        if (isImage) {
          base.dataUrl = await readAsDataUrl(file);
          base.previewUrl = base.dataUrl;
        } else if (isTextLike) {
          const text = await file.text();
          base.text = text.length > MAX_TEXT_CHARS ? text.slice(0, MAX_TEXT_CHARS) + "\n…[truncated]" : text;
        }
      } catch {
        error = `Couldn't read ${file.name}.`;
        continue;
      }
      accepted.push(base);
    }
    if (accepted.length > 0) {
      setAttachments((prev) => [...prev, ...accepted].slice(0, MAX_FILES));
    }
    setNotice(error);
  }

  function removeAttachment(id: string) {
    setAttachments((prev) => prev.filter((a) => a.id !== id));
  }

  function handleSendCurrent() {
    const textarea = textareaRef.current;
    const displayText = textarea?.value.trim() || "";
    if (isProcessingQueue || !conversationId) return;
    if (!displayText && attachments.length === 0) return;

    let fullText = displayText;
    for (const att of attachments) {
      if (att.kind === "text" && att.text) {
        fullText += `\n\n--- Attached file: ${att.name} ---\n${att.text}`;
      } else if (att.kind === "image") {
        fullText += `\n\n[Attached image: ${att.name}]`;
      } else if (att.kind === "text") {
        fullText += `\n\n[Attached file: ${att.name}]`;
      } else {
        fullText += `\n\n[Attached file: ${att.name} (${formatSize(att.size)})]`;
      }
    }
    if (!fullText.trim()) {
      fullText = "Please look at the attached file(s).";
    }

    onSend(
      displayText,
      fullText,
      attachments.map(({ name, type, size, kind, text, dataUrl }) => ({ name, type, size, kind, text, dataUrl }))
    );
    setAttachments([]);
    setNotice(null);
    if (textarea) {
      textarea.value = "";
      textarea.style.height = "auto";
    }
  }

  return (
    <form
      className="input-form"
      onSubmit={(e) => {
        e.preventDefault();
        handleSendCurrent();
      }}
    >
      <div
        className={`input-wrapper${dragging ? " dragging" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          void addFiles(e.dataTransfer.files);
        }}
      >
        {attachments.length > 0 && (
          <div className="attachment-chips">
            {attachments.map((att) => (
              <span key={att.id} className="attachment-chip" title={`${att.name} (${formatSize(att.size)})`}>
                {att.kind === "image" && att.previewUrl ? (
                  <img src={att.previewUrl} alt="" className="attachment-chip-img" />
                ) : (
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                    <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                    <path d="M14 2v6h6" />
                  </svg>
                )}
                <span className="attachment-chip-name">{att.name}</span>
                <span className="attachment-chip-size">{formatSize(att.size)}</span>
                <button type="button" className="attachment-chip-remove" onClick={() => removeAttachment(att.id)} aria-label={`Remove ${att.name}`}>
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true">
                    <line x1="18" y1="6" x2="6" y2="18" />
                    <line x1="6" y1="6" x2="18" y2="18" />
                  </svg>
                </button>
              </span>
            ))}
          </div>
        )}
        {notice && <div className="attachment-notice" role="alert">{notice}</div>}
        <div className="input-row">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            hidden
            accept="image/*,.txt,.md,.json,.csv,.log,.ts,.tsx,.js,.jsx,.py,.css,.html,.xml,.yaml,.yml,.toml,.ini,.sh,.sql,.java,.go,.rs,.c,.h,.cpp,.rb,.php,.pdf"
            onChange={(e) => {
              if (e.target.files) void addFiles(e.target.files);
              e.target.value = "";
            }}
          />
          <button
            type="button"
            className="attach-btn"
            disabled={!conversationId}
            onClick={() => fileInputRef.current?.click()}
            aria-label="Attach files"
            title="Attach files (or drop them here)"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <path d="M21.4 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48" />
            </svg>
          </button>
          <textarea
            ref={textareaRef}
            rows={1}
            placeholder={isProcessingQueue ? "Processing queued messages..." : "Message ZEUS..."}
            disabled={!conversationId}
            onPaste={(e) => {
              if (e.clipboardData.files.length > 0) {
                e.preventDefault();
                void addFiles(e.clipboardData.files);
              }
            }}
            onInput={(e) => {
              const el = e.currentTarget;
              el.style.height = "auto";
              el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSendCurrent();
              }
            }}
            autoFocus
          />
          {isProcessingQueue ? (
            <button type="button" disabled={!conversationId} className="cancel-btn" aria-label="Cancel" onClick={onCancel}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="6" y="6" width="12" height="12" rx="2" />
              </svg>
              <span className="btn-text">Cancel</span>
            </button>
          ) : (
            <button
              type="submit"
              disabled={!conversationId}
              className="send-btn"
              aria-label="Send"
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <line x1="22" y1="2" x2="11" y2="13" />
                <polygon points="22 2 15 22 11 13 2 9 22 2" />
              </svg>
            </button>
          )}
        </div>
      </div>
      <div className="input-form-model">
        <ModelSelector />
      </div>
    </form>
  );
}
