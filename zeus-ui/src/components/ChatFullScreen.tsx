import { useChatStore } from "../stores/chatStore";
import MessageList from "./MessageList";
import ChatInputForm from "./ChatInputForm";
import type { AttachmentPayload } from "../types/attachment";

interface ChatFullScreenProps {
  conversationId: number | null;
  isProcessingQueue: boolean;
  queuedCount: number;
  onSend: (displayText: string, fullText: string, attachments: AttachmentPayload[]) => void;
  onCancel: () => void;
}

export default function ChatFullScreen({ conversationId, isProcessingQueue, queuedCount, onSend, onCancel }: ChatFullScreenProps) {
  const { messages } = useChatStore();
  return (
    <div className="focus-view-chat">
      {queuedCount > 0 && (
        <div className="message-queue-top">
          <span className="queue-badge">{queuedCount} waiting...</span>
        </div>
      )}
      <div className="chat-messages-scroll">
        <MessageList messages={messages} loading={isProcessingQueue || queuedCount > 0} />
      </div>
      <ChatInputForm
        conversationId={conversationId}
        isProcessingQueue={isProcessingQueue}
        onSend={onSend}
        onCancel={onCancel}
      />
    </div>
  );
}
