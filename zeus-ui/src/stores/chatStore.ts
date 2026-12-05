import { create } from "zustand";

export interface ChatMessage {
  id: number;
  role: "user" | "assistant" | "system" | "tool";
  content: string;
  timestamp: string;
  metadata?: any;
}

interface ChatStore {
  messages: ChatMessage[];
  conversationId: number | null;
  loading: boolean;
  addMessage: (msg: ChatMessage) => void;
  setMessages: (msgs: ChatMessage[]) => void;
  setConversationId: (id: number | null) => void;
  setLoading: (loading: boolean) => void;
  clear: () => void;
}

export const useChatStore = create<ChatStore>((set) => ({
  messages: [],
  conversationId: null,
  loading: false,
  addMessage: (msg) => set((s) => ({ messages: [...s.messages, msg] })),
  setMessages: (msgs) => set({ messages: msgs }),
  setConversationId: (id) => set({ conversationId: id }),
  setLoading: (loading) => set({ loading }),
  clear: () => set({ messages: [], conversationId: null }),
}));
