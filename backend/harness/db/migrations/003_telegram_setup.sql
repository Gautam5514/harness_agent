-- One-tap Telegram setup: our setup bot creates each coach's bot ("Managed Bots").

-- The coach's own Telegram account, learned when they open the setup bot from the
-- dashboard. Lets us match "who created this bot" to a coach.
ALTER TABLE coaches ADD COLUMN telegram_user_id bigint UNIQUE;

-- True when the bot was created through our setup bot (we can fetch its token).
ALTER TABLE bots ADD COLUMN managed boolean NOT NULL DEFAULT false;

-- Short-lived codes in the dashboard link t.me/<setup bot>?start=<code>.
CREATE TABLE setup_codes (
    code        text PRIMARY KEY,
    coach_id    uuid NOT NULL REFERENCES coaches(id) ON DELETE CASCADE,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX setup_codes_coach ON setup_codes (coach_id);
