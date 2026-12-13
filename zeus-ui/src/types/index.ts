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
  provider?: string;
  created_at: string;
  updated_at: string;
}

/** Shape returned by GET /api/v1/models (local, openrouter, groq, all). */
export interface ModelInfo {
  name: string;
  model?: string;
  provider?: string;
  profile?: string;
  cost_tier?: string;
  context_window?: number;
  strengths?: string[];
  aliases?: string[];
  is_default?: boolean;
  size?: number;
  digest?: string;
  details?: {
    family?: string;
    families?: string[];
    format?: string;
    parameter_size?: string;
    quantization_level?: string;
  };
}
