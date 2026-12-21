# Database ERD

Source of truth: `backend/app/models/` and the Alembic migrations in `backend/migrations/versions/`.
Enum columns are stored as `VARCHAR` with a `CHECK` constraint.

```mermaid
erDiagram
    users ||--o| user_settings : has
    users ||--o{ conversations : owns
    conversations ||--o{ messages : contains
    users ||--o{ image_generations : requests
    users ||--o{ documents : uploads
    documents ||--o{ document_chunks : "split into"
    users |o--o{ usage_logs : "generates (SET NULL on delete)"
    ai_providers ||--o{ ai_models : offers
    ai_models |o--o| ai_models : "fallback_model_id"
    ai_models |o--o{ conversations : "used by"
    ai_models |o--o{ user_settings : "default for"
    ai_models |o--o{ messages : "answered"
    ai_providers |o--o{ usage_logs : ""
    ai_models |o--o{ usage_logs : ""
    ai_providers |o--o{ image_generations : ""
    admin_users |o--o{ audit_logs : performs
    admin_users |o--o{ announcements : creates
    announcements ||--o{ announcement_deliveries : "delivered as"
    users ||--o{ announcement_deliveries : receives

    users {
        bigint id PK
        bigint telegram_id UK
        varchar username
        varchar first_name
        varchar last_name
        varchar language
        varchar status "active|inactive|banned"
        text ban_reason
        timestamptz last_active_at
        timestamptz created_at
        timestamptz updated_at
    }
    user_settings {
        bigint id PK
        bigint user_id FK,UK
        bigint default_model_id FK
        varchar language
        varchar response_style "balanced|concise|detailed"
        bool notification_enabled
        bool save_history
        int context_messages
    }
    ai_providers {
        bigint id PK
        varchar name UK
        varchar provider_type "gemini|openai|openrouter"
        text encrypted_api_key "Fernet"
        varchar api_key_hint
        varchar base_url
        varchar status "active|disabled|error"
        int priority
        timestamptz last_health_check_at
        text last_error
    }
    ai_models {
        bigint id PK
        bigint provider_id FK
        varchar model_identifier "UK with provider_id"
        varchar display_name
        varchar model_type "text|image|transcription|tts|embedding"
        varchar category "general|reasoning|coding|fast|image|other"
        jsonb capabilities
        bool is_enabled
        bool is_default "one per model_type"
        bigint fallback_model_id FK
        numeric input_cost_per_million
        numeric output_cost_per_million
        int max_context_tokens
        int sort_order
    }
    conversations {
        bigint id PK
        bigint user_id FK
        varchar title
        bigint model_id FK
        varchar conversation_type "chat|coding|translation|document|voice"
    }
    messages {
        bigint id PK
        bigint conversation_id FK
        varchar role "system|user|assistant"
        text content
        bigint model_id FK
        int input_tokens
        int output_tokens
        timestamptz created_at
    }
    image_generations {
        bigint id PK
        bigint user_id FK
        bigint provider_id FK
        bigint model_id FK
        text prompt
        varchar image_path
        varchar telegram_file_id
        varchar status "pending|processing|completed|failed"
        text error_message
        timestamptz completed_at
    }
    documents {
        bigint id PK
        bigint user_id FK
        varchar file_name
        varchar file_type "pdf|docx|txt|csv|xlsx"
        varchar file_path "temporary"
        bigint file_size
        varchar processing_status
        int chunk_count
        timestamptz processed_at
    }
    document_chunks {
        bigint id PK
        bigint document_id FK
        int chunk_index "UK with document_id"
        text content
        int token_count
    }
    usage_logs {
        bigint id PK
        bigint user_id FK
        bigint provider_id FK
        bigint model_id FK
        varchar request_type
        int input_tokens
        int output_tokens
        numeric estimated_cost
        int response_time_ms
        varchar status "success|error|timeout|rate_limited|quota_exceeded"
        varchar error_code
        timestamptz created_at
    }
    admin_users {
        bigint id PK
        varchar name
        varchar email UK
        varchar password_hash "Argon2id"
        varchar role "super_admin|admin|support"
        varchar status "active|disabled"
        timestamptz last_login_at
    }
    audit_logs {
        bigint id PK
        bigint admin_id FK
        varchar action
        varchar resource_type
        varchar resource_id
        jsonb details
        varchar ip_address
        timestamptz created_at
    }
    announcements {
        bigint id PK
        varchar title
        text content
        varchar target_type "all|selected"
        varchar status "draft|scheduled|sending|sent|failed|cancelled"
        timestamptz scheduled_at
        timestamptz sent_at
        bigint created_by FK
        int total_recipients
        int sent_count
        int failed_count
    }
    announcement_deliveries {
        bigint id PK
        bigint announcement_id FK
        bigint user_id FK
        varchar status "pending|sent|failed|blocked"
        varchar error_message
        timestamptz sent_at
    }
    system_settings {
        bigint id PK
        varchar setting_key UK
        jsonb setting_value
        text description
        timestamptz updated_at
    }
```

## Delete behaviour

| When this is deleted | Effect |
|---|---|
| user | conversations, messages, settings, documents, chunks, image generations, deliveries are **deleted**; usage_logs keep the row with `user_id = NULL` (anonymous statistics) |
| provider | its models are deleted; usage/image rows keep history with `provider_id = NULL` |
| model | conversations, settings, messages, usage keep their rows with `model_id = NULL`; other models' `fallback_model_id` becomes NULL |
| admin | audit logs and announcements keep their rows with the admin reference set to NULL |

## Additions beyond the original specification

| Addition | Reason |
|---|---|
| `ai_models.category`, `fallback_model_id`, cost columns, `sort_order` | model picker categories, fallback routing, cost estimation |
| `ai_providers.api_key_hint`, `priority`, health columns | show which key is set without decrypting; provider health display |
| `user_settings.save_history`, `context_messages` | the "conversation preferences" setting |
| `conversations.conversation_type`, `messages.model_id` | separate chat, coding and translation histories; record which model answered |
| `document_chunks` | retrieval over large documents instead of sending the whole file |
| `announcement_deliveries` | per-user delivery status and selected-user targeting |
| `users.ban_reason`, `admin_users.last_login_at`, `audit_logs.details/ip_address` | moderation and audit |
