export interface Message {
  id: number;
  role: string;
  content: string;
  timestamp: string;
  metadata?: any;
}

export interface Conversation {
  id: number;
  title: string;
  model_used?: string;
  created_at: string;
  updated_at: string;
}
