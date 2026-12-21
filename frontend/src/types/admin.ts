export type AdminRole = "super_admin" | "admin" | "support";
export type AdminStatus = "active" | "disabled";
export type UserStatus = "active" | "inactive" | "banned";
export type ProviderType = "gemini" | "openai" | "openrouter";
export type ProviderStatus = "active" | "disabled" | "error";
export type ModelType = "text" | "image" | "transcription" | "tts" | "embedding";
export type ModelCategory = "general" | "reasoning" | "coding" | "fast" | "image" | "other";
export type JobStatus = "pending" | "processing" | "completed" | "failed";
export type AnnouncementStatus = "draft" | "scheduled" | "sending" | "sent" | "failed" | "cancelled";

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface AdminUser {
  id: number;
  name: string;
  email: string;
  role: AdminRole;
  status: AdminStatus;
  last_login_at: string | null;
  created_at: string;
}

export interface OverviewStats {
  total_users: number;
  active_users_24h: number;
  banned_users: number;
  total_conversations: number;
  total_messages: number;
  total_documents: number;
  total_images: number;
  requests_24h: number;
  errors_24h: number;
  total_cost_usd: string;
  active_providers: number;
  enabled_models: number;
}

export interface BreakdownItem {
  label: string;
  requests: number;
  errors: number;
  input_tokens: number;
  output_tokens: number;
  estimated_cost: string;
  avg_latency_ms: number;
}

export interface DailyUsagePoint {
  day: string;
  requests: number;
  errors: number;
  estimated_cost: string;
}

export interface AnalyticsResponse {
  days: number;
  total_requests: number;
  total_errors: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_cost_usd: string;
  by_request_type: BreakdownItem[];
  by_model: BreakdownItem[];
  daily: DailyUsagePoint[];
}

export interface TelegramUser {
  id: number;
  telegram_id: number;
  username: string | null;
  first_name: string | null;
  last_name: string | null;
  language: string;
  status: UserStatus;
  ban_reason: string | null;
  last_active_at: string | null;
  created_at: string;
}

export interface AIProvider {
  id: number;
  name: string;
  provider_type: ProviderType;
  base_url: string | null;
  api_key_hint: string;
  status: ProviderStatus;
  priority: number;
  last_error: string | null;
  last_health_check_at: string | null;
  created_at: string;
}

export interface AIModel {
  id: number;
  provider_id: number;
  provider_name: string;
  model_identifier: string;
  display_name: string;
  model_type: ModelType;
  category: ModelCategory;
  is_enabled: boolean;
  is_default: boolean;
  fallback_model_id: number | null;
  max_context_tokens: number | null;
  input_cost_per_million: string | null;
  output_cost_per_million: string | null;
  sort_order: number;
}

export interface ConversationAdmin {
  id: number;
  user_id: number;
  user_telegram_id: number | null;
  user_name: string | null;
  title: string;
  conversation_type: string;
  model_name: string | null;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface MessageAdmin {
  id: number;
  role: "system" | "user" | "assistant";
  content: string;
  input_tokens: number | null;
  output_tokens: number | null;
  created_at: string;
}

export interface ImageAdmin {
  id: number;
  user_id: number;
  user_telegram_id: number | null;
  prompt: string;
  model_name: string | null;
  status: JobStatus;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface DocumentAdmin {
  id: number;
  user_id: number;
  user_telegram_id: number | null;
  file_name: string;
  file_type: string;
  file_size: number;
  chunk_count: number;
  processing_status: JobStatus;
  error_message: string | null;
  created_at: string;
  processed_at: string | null;
}

export interface Announcement {
  id: number;
  title: string;
  content: string;
  target_type: "all" | "selected";
  status: AnnouncementStatus;
  scheduled_at: string | null;
  sent_at: string | null;
  total_recipients: number;
  sent_count: number;
  failed_count: number;
  created_at: string;
}

export interface AuditLog {
  id: number;
  admin_id: number | null;
  admin_email: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown> | null;
  ip_address: string | null;
  created_at: string;
}

export interface SystemSetting {
  id: number;
  setting_key: string;
  setting_value: unknown;
  description: string | null;
  updated_at: string;
}
