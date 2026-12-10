-- Link coaches to Neon Auth users, and track Telegram updates already handled.

ALTER TABLE coaches ADD COLUMN auth_user_id text UNIQUE;

-- Telegram retries a webhook that did not answer 200; this stops double jobs.
ALTER TABLE bots ADD COLUMN last_update_id bigint;
ALTER TABLE bots ADD COLUMN pairing_created_at timestamptz;

ALTER TABLE findings ADD COLUMN feedback_at timestamptz;
