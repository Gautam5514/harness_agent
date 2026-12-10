-- Harness for coaches: first schema.
-- Every table that holds a coach's data has coach_id, and every query filters by it.

CREATE TABLE coaches (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email       text NOT NULL UNIQUE CHECK (position('@' IN email) > 1),
    name        text NOT NULL DEFAULT '',
    plan        text NOT NULL DEFAULT 'trial',
    daily_limit_usd numeric(8,2) NOT NULL DEFAULT 2.00 CHECK (daily_limit_usd >= 0),
    timezone    text NOT NULL DEFAULT 'Asia/Kolkata',
    created_at  timestamptz NOT NULL DEFAULT now(),
    deleted_at  timestamptz
);

CREATE TABLE coach_profiles (
    coach_id    uuid PRIMARY KEY REFERENCES coaches(id) ON DELETE CASCADE,
    data        jsonb NOT NULL,          -- CoachProfile.to_dict()
    updated_at  timestamptz NOT NULL DEFAULT now()
);

-- API keys, encrypted with AES-256-GCM. The plaintext never touches the database.
CREATE TABLE api_keys (
    coach_id    uuid NOT NULL REFERENCES coaches(id) ON DELETE CASCADE,
    provider    text NOT NULL CHECK (provider IN ('anthropic', 'openai', 'groq', 'gemini')),
    ciphertext  bytea NOT NULL,
    key_version smallint NOT NULL,       -- which master key encrypted it (for rotation)
    hint        text NOT NULL,           -- 'sk-a…a9F2', safe to show
    status      text NOT NULL DEFAULT 'unchecked',  -- unchecked | ok | rejected
    checked_at  timestamptz,
    updated_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (coach_id, provider)
);

-- Telegram bots, one per coach.
CREATE TABLE bots (
    coach_id        uuid PRIMARY KEY REFERENCES coaches(id) ON DELETE CASCADE,
    telegram_bot_id bigint NOT NULL UNIQUE,
    username        text NOT NULL,
    token_cipher    bytea NOT NULL,
    key_version     smallint NOT NULL,
    webhook_secret_hash text NOT NULL,   -- sha256 of the X-Telegram-Bot-Api-Secret-Token
    owner_chat_id   bigint,              -- set after pairing
    pairing_code    text,
    status          text NOT NULL DEFAULT 'pending',  -- pending | active | disabled
    created_at      timestamptz NOT NULL DEFAULT now()
);

-- Jobs double as the work queue (SELECT ... FOR UPDATE SKIP LOCKED).
CREATE TABLE jobs (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    coach_id    uuid NOT NULL REFERENCES coaches(id) ON DELETE CASCADE,
    kind        text NOT NULL CHECK (kind IN ('question', 'brief', 'competitor')),
    args        jsonb NOT NULL DEFAULT '{}',
    source      text NOT NULL DEFAULT 'api',   -- api | telegram | schedule
    reply_chat_id bigint,                      -- where to send the result
    status      text NOT NULL DEFAULT 'queued'
                CHECK (status IN ('queued', 'running', 'done', 'failed')),
    attempts    smallint NOT NULL DEFAULT 0,
    cost_usd    numeric(10,4) NOT NULL DEFAULT 0,
    error       text NOT NULL DEFAULT '',
    message     text NOT NULL DEFAULT '',      -- what the coach was told on failure
    day         date NOT NULL DEFAULT ((now() AT TIME ZONE 'UTC')::date),  -- UTC, like the runner
    created_at  timestamptz NOT NULL DEFAULT now(),
    started_at  timestamptz,
    finished_at timestamptz
);
-- At most one running job per coach, enforced by the database itself.
CREATE UNIQUE INDEX jobs_one_running_per_coach ON jobs (coach_id) WHERE status = 'running';
CREATE INDEX jobs_queue ON jobs (created_at) WHERE status = 'queued';
CREATE INDEX jobs_coach_day ON jobs (coach_id, day);

CREATE TABLE reports (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    coach_id    uuid NOT NULL REFERENCES coaches(id) ON DELETE CASCADE,
    job_id      bigint NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    kind        text NOT NULL,
    title       text NOT NULL,
    summary     text NOT NULL DEFAULT '',
    actions     jsonb NOT NULL DEFAULT '[]',
    cost_usd    numeric(10,4) NOT NULL DEFAULT 0,
    file_key    text,                    -- markdown copy in object storage
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX reports_coach ON reports (coach_id, created_at DESC);

CREATE TABLE findings (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    coach_id    uuid NOT NULL REFERENCES coaches(id) ON DELETE CASCADE,
    report_id   bigint NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    key         text NOT NULL,           -- finding_key(): same source + title
    kind        text NOT NULL,
    title       text NOT NULL,
    detail      text NOT NULL DEFAULT '',
    why_it_matters text NOT NULL DEFAULT '',
    source_url  text NOT NULL,
    source_date text NOT NULL DEFAULT '',
    confidence  text NOT NULL DEFAULT 'medium',
    feedback    text CHECK (feedback IN ('useful', 'wrong')),
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (coach_id, key)               -- "only what's new" is per coach
);

CREATE TABLE schedules (
    coach_id    uuid NOT NULL REFERENCES coaches(id) ON DELETE CASCADE,
    kind        text NOT NULL,
    weekday     smallint NOT NULL CHECK (weekday BETWEEN 0 AND 6),  -- 0 = Monday
    hour        smallint NOT NULL CHECK (hour BETWEEN 0 AND 23),
    args        jsonb NOT NULL DEFAULT '{}',
    enabled     boolean NOT NULL DEFAULT true,
    last_run_on date,
    PRIMARY KEY (coach_id, kind)
);
