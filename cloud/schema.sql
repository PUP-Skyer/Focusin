CREATE TABLE app.account_connections (
  id uuid PRIMARY KEY,
  owner_id text NOT NULL,
  provider text NOT NULL,
  provider_user_id text NOT NULL,
  provider_tenant_key text NOT NULL,
  display_name text NOT NULL,
  avatar_url text NOT NULL,
  token_cipher text NOT NULL,
  token_nonce text NOT NULL,
  access_expires_at timestamptz NOT NULL,
  connected_at timestamptz NOT NULL DEFAULT now(),
  last_sync_at timestamptz,
  UNIQUE (owner_id, provider)
);
CREATE TABLE app.feishu_app_credentials (
  owner_id text PRIMARY KEY,
  credential_cipher text NOT NULL,
  credential_nonce text NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE app.oauth_states (
  state_hash text PRIMARY KEY,
  owner_id text NOT NULL,
  provider text NOT NULL,
  verifier_cipher text NOT NULL,
  verifier_nonce text NOT NULL,
  expires_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE app.chat_subscriptions (
  id uuid PRIMARY KEY,
  owner_id text NOT NULL,
  connection_id uuid NOT NULL REFERENCES app.account_connections (id),
  chat_id text NOT NULL,
  chat_name text NOT NULL,
  chat_type text NOT NULL,
  selected boolean NOT NULL DEFAULT false,
  sync_mode text NOT NULL DEFAULT 'important',
  keywords jsonb,
  page_token text NOT NULL DEFAULT '',
  caught_up boolean NOT NULL DEFAULT false,
  last_synced_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (connection_id, chat_id)
);
CREATE TABLE app.source_messages (
  id uuid PRIMARY KEY,
  owner_id text NOT NULL,
  connection_id uuid NOT NULL REFERENCES app.account_connections (id),
  chat_id text NOT NULL,
  message_id text NOT NULL,
  sender_id text NOT NULL,
  sender_name text NOT NULL,
  sender_avatar_url text NOT NULL,
  message_type text NOT NULL,
  body text NOT NULL,
  important boolean NOT NULL DEFAULT false,
  links jsonb,
  mentions jsonb,
  created_at timestamptz NOT NULL,
  stored_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (connection_id, message_id)
);
CREATE INDEX account_connections_owner_idx ON app.account_connections (owner_id);
CREATE INDEX oauth_states_expires_idx ON app.oauth_states (expires_at);
CREATE INDEX chat_subscriptions_owner_idx ON app.chat_subscriptions (owner_id, selected);
CREATE INDEX source_messages_owner_created_idx ON app.source_messages (owner_id, created_at);
CREATE INDEX source_messages_chat_created_idx ON app.source_messages (owner_id, chat_id, created_at);
