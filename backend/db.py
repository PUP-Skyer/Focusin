import datetime
import os
import secrets
import sqlite3
from contextlib import closing

BASE = os.environ.get("FOCUSIN_DATA_DIR") or os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("FOCUSIN_DB", os.path.join(BASE, "focusin.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels(
  key TEXT PRIMARY KEY, name TEXT, type TEXT, status TEXT DEFAULT 'on');

CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel_key TEXT NOT NULL, account_key TEXT DEFAULT '', conv_key TEXT NOT NULL, conv_title TEXT,
  sender TEXT, sender_id TEXT DEFAULT '', sender_avatar TEXT DEFAULT '',
  ts TEXT, text TEXT,
  grp TEXT DEFAULT '', star INTEGER DEFAULT 0, links TEXT DEFAULT '[]',
  dedup_key TEXT UNIQUE, created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(channel_key, conv_key);
CREATE INDEX IF NOT EXISTS idx_msg_ts ON messages(ts);

CREATE TABLE IF NOT EXISTS attachments(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  message_id INTEGER NOT NULL,
  filename TEXT, mime TEXT, size INTEGER, storage_key TEXT,
  created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_attachment_message ON attachments(message_id);

CREATE TABLE IF NOT EXISTS schedule_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, start_at TEXT,
  remind_minutes INTEGER DEFAULT 60, source_msg_id INTEGER,
  status TEXT DEFAULT 'pending',
  dedup_key TEXT UNIQUE, created_at TEXT);

CREATE TABLE IF NOT EXISTS todos(
  id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, source_msg_id INTEGER,
  done INTEGER DEFAULT 0, quadrant TEXT DEFAULT '', created_at TEXT);

CREATE TABLE IF NOT EXISTS work_tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT DEFAULT '', title TEXT, goal TEXT,
  status TEXT DEFAULT 'awaiting_authorization'
    CHECK(status IN ('awaiting_authorization','running','waiting_approval',
                     'review','completed','cancelled','failed')),
  steps_json TEXT DEFAULT '[]', current_step INTEGER DEFAULT 0,
  result TEXT DEFAULT '', model TEXT DEFAULT '', reasoning_effort TEXT DEFAULT 'medium',
  source_msg_id INTEGER, attachment_ids_json TEXT DEFAULT '[]',
  created_at TEXT, updated_at TEXT);

CREATE TABLE IF NOT EXISTS work_task_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, task_id INTEGER NOT NULL,
  type TEXT, payload TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS approvals(
  id INTEGER PRIMARY KEY AUTOINCREMENT, tool TEXT, args TEXT, risk TEXT,
  status TEXT DEFAULT 'pending', decision TEXT, created_at TEXT, decided_at TEXT);

CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, tool TEXT, args TEXT,
  risk TEXT, approval_id INTEGER, result TEXT);

CREATE TABLE IF NOT EXISTS chat_messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, content TEXT, ts TEXT,
  session_id TEXT DEFAULT 'legacy', skill_id TEXT DEFAULT '', channel TEXT DEFAULT '');

CREATE TABLE IF NOT EXISTS chat_sessions(
  id TEXT PRIMARY KEY, title TEXT DEFAULT '新对话', created_at TEXT, updated_at TEXT,
  sort_order INTEGER DEFAULT 0);

CREATE TABLE IF NOT EXISTS workflow_runs(
  id TEXT PRIMARY KEY, session_id TEXT, workflow_id TEXT, status TEXT,
  result TEXT, created_at TEXT, automation_id INTEGER DEFAULT 0);

CREATE TABLE IF NOT EXISTS custom_workflows(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
  description TEXT DEFAULT '', nodes_json TEXT NOT NULL, edges_json TEXT NOT NULL,
  canvas_json TEXT DEFAULT '{}', created_at TEXT, updated_at TEXT);

CREATE TABLE IF NOT EXISTS drafts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, content TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS chat_attachments(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL, name TEXT, relative_path TEXT,
  mime TEXT, size INTEGER, storage_key TEXT NOT NULL,
  kind TEXT DEFAULT 'file', group_key TEXT DEFAULT '', created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_chat_attachment_session ON chat_attachments(session_id, id);

CREATE TABLE IF NOT EXISTS workspaces(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL, path TEXT NOT NULL UNIQUE,
  access TEXT DEFAULT 'read', created_at TEXT, updated_at TEXT);

CREATE TABLE IF NOT EXISTS llm_providers(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL, base_url TEXT NOT NULL, api_key TEXT DEFAULT '',
  models_json TEXT DEFAULT '[]', default_model TEXT DEFAULT '',
  is_default INTEGER DEFAULT 0, created_at TEXT, updated_at TEXT);

CREATE TABLE IF NOT EXISTS automations(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
  workflow_id TEXT NOT NULL, interval_minutes INTEGER DEFAULT 60,
  enabled INTEGER DEFAULT 1, last_run_at TEXT, last_error TEXT DEFAULT '',
  next_run_at TEXT NOT NULL, created_at TEXT, updated_at TEXT,
 description TEXT DEFAULT '', execution_location TEXT DEFAULT 'local',
 weekdays TEXT DEFAULT '[1,2,3,4,5]', expires_at TEXT DEFAULT '',
 output_mode TEXT DEFAULT 'separate', direct_execution INTEGER DEFAULT 0,
 agent_id INTEGER DEFAULT 0);

CREATE TABLE IF NOT EXISTS goals(
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
  status TEXT DEFAULT 'active', progress INTEGER DEFAULT 0,
  note TEXT DEFAULT '', updated_at TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS knowledge_docs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
  content TEXT NOT NULL, source TEXT DEFAULT '', created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_knowledge_created ON knowledge_docs(created_at);

CREATE TABLE IF NOT EXISTS agent_profiles(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, role TEXT DEFAULT '',
  instructions TEXT DEFAULT '', model TEXT DEFAULT '', created_at TEXT, updated_at TEXT,
  workflow_id TEXT DEFAULT 'daily_brief', schedule TEXT DEFAULT '', workspace_name TEXT DEFAULT '',
  integration_key TEXT DEFAULT '', accent TEXT DEFAULT '', preset_key TEXT DEFAULT '');

CREATE TABLE IF NOT EXISTS agent_runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, agent_id INTEGER NOT NULL,
  prompt TEXT NOT NULL, status TEXT DEFAULT 'running', result TEXT DEFAULT '',
  created_at TEXT, updated_at TEXT);

CREATE TABLE IF NOT EXISTS knowledge_sources(
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,
  name TEXT NOT NULL, config_json TEXT DEFAULT '{}', active INTEGER DEFAULT 1,
  last_synced_at TEXT DEFAULT '', last_error TEXT DEFAULT '', created_at TEXT);

CREATE TABLE IF NOT EXISTS knowledge_items(
  id INTEGER PRIMARY KEY AUTOINCREMENT, source_id INTEGER NOT NULL,
  external_id TEXT NOT NULL, parent_id TEXT DEFAULT '', title TEXT NOT NULL,
  path TEXT DEFAULT '', content TEXT DEFAULT '', kind TEXT DEFAULT 'document',
  updated_at TEXT, UNIQUE(source_id, external_id));
CREATE INDEX IF NOT EXISTS idx_knowledge_item_tree ON knowledge_items(source_id,parent_id,id);

CREATE TABLE IF NOT EXISTS agent_turns(
  request_id TEXT PRIMARY KEY, session_id TEXT NOT NULL,
  status TEXT DEFAULT 'running', model TEXT DEFAULT '', skill_id TEXT DEFAULT '',
  channel TEXT DEFAULT '', rounds INTEGER DEFAULT 0, tool_calls INTEGER DEFAULT 0,
  error TEXT DEFAULT '', created_at TEXT, updated_at TEXT);
CREATE INDEX IF NOT EXISTS idx_agent_turn_session ON agent_turns(session_id,created_at);

CREATE TABLE IF NOT EXISTS agent_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT NOT NULL,
  type TEXT, name TEXT DEFAULT '', risk TEXT, ok INTEGER,
  duration_ms INTEGER, payload_json TEXT DEFAULT '{}', created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_agent_event_turn ON agent_events(request_id,id);

CREATE TABLE IF NOT EXISTS agent_llm_calls(
  id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT NOT NULL, round_no INTEGER,
  model TEXT, status TEXT, input_tokens INTEGER, output_tokens INTEGER,
  cached_input_tokens INTEGER, ttft_ms INTEGER, duration_ms INTEGER,
  error TEXT DEFAULT '', created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_agent_llm_turn ON agent_llm_calls(request_id,id);

CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS sender_aliases(
  channel_key TEXT NOT NULL,
  sender_id TEXT NOT NULL,
  name TEXT NOT NULL,
  updated_at TEXT,
  PRIMARY KEY(channel_key, sender_id));

CREATE TABLE IF NOT EXISTS subscriptions(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel_key TEXT NOT NULL, account_key TEXT DEFAULT '', conv_key TEXT NOT NULL, conv_title TEXT,
  active INTEGER DEFAULT 1, added_at TEXT, keywords TEXT DEFAULT '[]',
  UNIQUE(channel_key, account_key, conv_key));

CREATE TABLE IF NOT EXISTS conversation_summaries(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel_key TEXT NOT NULL, account_key TEXT DEFAULT '', conv_key TEXT NOT NULL,
  conv_title TEXT DEFAULT '', summary TEXT DEFAULT '',
  key_points_json TEXT DEFAULT '[]', action_items_json TEXT DEFAULT '[]',
  decisions_json TEXT DEFAULT '[]', participants_json TEXT DEFAULT '[]',
  message_count INTEGER DEFAULT 0, last_msg_id INTEGER DEFAULT 0,
  mode TEXT DEFAULT 'rule', updated_at TEXT,
  UNIQUE(channel_key, account_key, conv_key));

CREATE TABLE IF NOT EXISTS rag_chunks(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_type TEXT NOT NULL,
  source_id TEXT NOT NULL,
  chunk_index INTEGER DEFAULT 0,
  title TEXT DEFAULT '',
  content TEXT NOT NULL,
  tokens TEXT DEFAULT '',
  meta_json TEXT DEFAULT '{}',
  content_hash TEXT DEFAULT '',
  embedding_model TEXT DEFAULT '',
  embedding_dim INTEGER DEFAULT 0,
  embedding_blob BLOB,
  updated_at TEXT,
  UNIQUE(source_type, source_id, chunk_index));
CREATE INDEX IF NOT EXISTS idx_rag_source ON rag_chunks(source_type, source_id);
CREATE VIRTUAL TABLE IF NOT EXISTS rag_chunks_fts USING fts5(
  title, content, tokens, tokenize='unicode61');
"""


def now_iso():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def q(sql, args=()):
    with closing(get_conn()) as c:
        return [dict(r) for r in c.execute(sql, args)]


def ex(sql, args=()):
    with closing(get_conn()) as c:
        rowcount = c.execute(sql, args).rowcount
        c.commit()
        return rowcount


def insert(sql, args=()):
    with closing(get_conn()) as c:
        row_id = c.execute(sql, args).lastrowid
        c.commit()
        return row_id


def init():
    with closing(get_conn()) as c:
        c.executescript(SCHEMA)
        chat_cols = {r["name"] for r in c.execute("PRAGMA table_info(chat_messages)")}
        if "session_id" not in chat_cols:
            c.execute("ALTER TABLE chat_messages ADD COLUMN session_id TEXT DEFAULT 'legacy'")
        if "skill_id" not in chat_cols:
            c.execute("ALTER TABLE chat_messages ADD COLUMN skill_id TEXT DEFAULT ''")
        if "channel" not in chat_cols:
            c.execute("ALTER TABLE chat_messages ADD COLUMN channel TEXT DEFAULT ''")
        c.execute("CREATE INDEX IF NOT EXISTS idx_chat_session ON chat_messages(session_id, id)")
        work_cols = {r["name"] for r in c.execute("PRAGMA table_info(work_tasks)")}
        work_migrations = {
            "session_id": "TEXT DEFAULT ''", "title": "TEXT", "goal": "TEXT",
            "status": "TEXT DEFAULT 'awaiting_authorization'",
            "steps_json": "TEXT DEFAULT '[]'", "current_step": "INTEGER DEFAULT 0",
            "result": "TEXT DEFAULT ''", "model": "TEXT DEFAULT ''",
            "reasoning_effort": "TEXT DEFAULT 'medium'", "source_msg_id": "INTEGER",
            "attachment_ids_json": "TEXT DEFAULT '[]'",
            "created_at": "TEXT", "updated_at": "TEXT",
        }
        for name, definition in work_migrations.items():
            if name not in work_cols:
                c.execute(f"ALTER TABLE work_tasks ADD COLUMN {name} {definition}")
        c.execute("CREATE INDEX IF NOT EXISTS idx_work_task_session ON work_tasks(session_id, id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_work_task_event_task ON work_task_events(task_id, id)")
        legacy_count = c.execute("SELECT COUNT(*) FROM chat_messages WHERE session_id='legacy'").fetchone()[0]
        if legacy_count and not c.execute("SELECT 1 FROM chat_sessions WHERE id='legacy'").fetchone():
            legacy_ts = now_iso()
            c.execute("INSERT INTO chat_sessions(id,title,created_at,updated_at) VALUES(?,?,?,?)",
                      ("legacy", "历史对话", legacy_ts, legacy_ts))
        session_cols = {r["name"] for r in c.execute("PRAGMA table_info(chat_sessions)")}
        if "sort_order" not in session_cols:
            c.execute("ALTER TABLE chat_sessions ADD COLUMN sort_order INTEGER DEFAULT 0")
            session_rows = c.execute(
                "SELECT id FROM chat_sessions ORDER BY updated_at DESC, created_at DESC").fetchall()
            for index, row in enumerate(session_rows, 1):
                c.execute("UPDATE chat_sessions SET sort_order=? WHERE id=?", (index, row["id"]))
        msg_cols = {r["name"] for r in c.execute("PRAGMA table_info(messages)")}
        if "account_key" not in msg_cols:
            c.execute("ALTER TABLE messages ADD COLUMN account_key TEXT DEFAULT ''")
        if "links" not in msg_cols:
            c.execute("ALTER TABLE messages ADD COLUMN links TEXT DEFAULT '[]'")
        if "sender_id" not in msg_cols:
            c.execute("ALTER TABLE messages ADD COLUMN sender_id TEXT DEFAULT ''")
        if "sender_avatar" not in msg_cols:
            c.execute("ALTER TABLE messages ADD COLUMN sender_avatar TEXT DEFAULT ''")
        if "triage_status" not in msg_cols:
            c.execute("ALTER TABLE messages ADD COLUMN triage_status TEXT DEFAULT 'rule'")
        if "triage_reason" not in msg_cols:
            c.execute("ALTER TABLE messages ADD COLUMN triage_reason TEXT DEFAULT ''")
        if "triage_confidence" not in msg_cols:
            c.execute("ALTER TABLE messages ADD COLUMN triage_confidence REAL DEFAULT 0.0")
        if "triage_meta" not in msg_cols:
            c.execute("ALTER TABLE messages ADD COLUMN triage_meta TEXT DEFAULT '{}'")
        sub_cols = {r["name"] for r in c.execute("PRAGMA table_info(subscriptions)")}
        if "account_key" not in sub_cols:
            c.execute("ALTER TABLE subscriptions RENAME TO subscriptions_old")
            c.execute("""CREATE TABLE subscriptions(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              channel_key TEXT NOT NULL, account_key TEXT DEFAULT '',
              conv_key TEXT NOT NULL, conv_title TEXT,
              active INTEGER DEFAULT 1, added_at TEXT, keywords TEXT DEFAULT '[]',
              UNIQUE(channel_key, account_key, conv_key))""")
            c.execute("INSERT INTO subscriptions(id, channel_key, account_key, conv_key, "
                      "conv_title, active, added_at) SELECT id, channel_key, '', conv_key, "
                      "conv_title, active, added_at FROM subscriptions_old")
            c.execute("DROP TABLE subscriptions_old")
        sub_cols = {r["name"] for r in c.execute("PRAGMA table_info(subscriptions)")}
        if "keywords" not in sub_cols:
            c.execute("ALTER TABLE subscriptions ADD COLUMN keywords TEXT DEFAULT '[]'")
        c.execute("CREATE INDEX IF NOT EXISTS idx_msg_account_conv "
                  "ON messages(channel_key, account_key, conv_key)")
        run_cols = {r["name"] for r in c.execute("PRAGMA table_info(workflow_runs)")}
        if "automation_id" not in run_cols:
            c.execute("ALTER TABLE workflow_runs ADD COLUMN automation_id INTEGER DEFAULT 0")
        custom_workflow_cols = {r["name"] for r in c.execute("PRAGMA table_info(custom_workflows)")}
        if "canvas_json" not in custom_workflow_cols:
            c.execute("ALTER TABLE custom_workflows ADD COLUMN canvas_json TEXT DEFAULT '{}'")
        automation_cols = {r["name"] for r in c.execute("PRAGMA table_info(automations)")}
        automation_migrations = {
            "description": "TEXT DEFAULT ''", "execution_location": "TEXT DEFAULT 'local'",
            "weekdays": "TEXT DEFAULT '[1,2,3,4,5]'", "expires_at": "TEXT DEFAULT ''",
            "output_mode": "TEXT DEFAULT 'separate'", "direct_execution": "INTEGER DEFAULT 0",
            "agent_id": "INTEGER DEFAULT 0",
        }
        for name, definition in automation_migrations.items():
            if name not in automation_cols:
                c.execute(f"ALTER TABLE automations ADD COLUMN {name} {definition}")
        profile_cols = {r["name"] for r in c.execute("PRAGMA table_info(agent_profiles)")}
        profile_migrations = {
            "workflow_id": "TEXT DEFAULT 'daily_brief'", "schedule": "TEXT DEFAULT ''",
            "workspace_name": "TEXT DEFAULT ''", "integration_key": "TEXT DEFAULT ''",
            "accent": "TEXT DEFAULT ''", "preset_key": "TEXT DEFAULT ''",
        }
        for name, definition in profile_migrations.items():
            if name not in profile_cols:
                c.execute(f"ALTER TABLE agent_profiles ADD COLUMN {name} {definition}")
        c.commit()


def reset():
    for suffix in ("", "-wal", "-shm"):
        p = DB_PATH + suffix
        if os.path.exists(p):
            os.remove(p)
    init()


def get_setting(key, default=None):
    rows = q("SELECT value FROM settings WHERE key=?", (key,))
    return rows[0]["value"] if rows else default


def sender_alias(channel_key, sender_id):
    rows = q("SELECT name FROM sender_aliases WHERE channel_key=? AND sender_id=?",
             (channel_key, sender_id))
    return rows[0]["name"] if rows else ""


def set_sender_alias(channel_key, sender_id, name):
    ex("INSERT INTO sender_aliases(channel_key,sender_id,name,updated_at) VALUES(?,?,?,?) "
       "ON CONFLICT(channel_key,sender_id) DO UPDATE SET name=excluded.name, updated_at=excluded.updated_at",
       (channel_key, sender_id, name, now_iso()))
    return ex("UPDATE messages SET sender=? WHERE channel_key=? AND sender_id=?",
              (name, channel_key, sender_id))


def set_setting(key, value):
    ex("INSERT INTO settings(key,value) VALUES(?,?) "
       "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def create_chat_session(title="新对话"):
    sid = secrets.token_hex(8)
    ts = now_iso()
    first = q("SELECT COALESCE(MIN(sort_order), 1) AS value FROM chat_sessions")
    sort_order = (first[0]["value"] or 1) - 1
    ex("INSERT INTO chat_sessions(id,title,created_at,updated_at,sort_order) VALUES(?,?,?,?,?)",
       (sid, title, ts, ts, sort_order))
    return {"id": sid, "title": title, "created_at": ts, "updated_at": ts,
            "sort_order": sort_order, "message_count": 0}


def list_chat_sessions():
    return q("""SELECT s.*, (
                 SELECT COUNT(*) FROM chat_messages m WHERE m.session_id=s.id
               ) AS message_count
               FROM chat_sessions s ORDER BY s.sort_order ASC, s.updated_at DESC""")


def rename_chat_session(session_id, title):
    title = str(title or "").strip()[:32]
    if not title:
        raise ValueError("会话名称不能为空")
    updated = ex("UPDATE chat_sessions SET title=?, updated_at=? WHERE id=?",
                 (title, now_iso(), session_id))
    if not updated:
        return None
    rows = q("""SELECT s.*, (
                  SELECT COUNT(*) FROM chat_messages m WHERE m.session_id=s.id
                ) AS message_count FROM chat_sessions s WHERE s.id=?""", (session_id,))
    return rows[0]


def reorder_chat_sessions(session_ids):
    ordered = list(dict.fromkeys(str(item) for item in session_ids))
    with closing(get_conn()) as c:
        rows = c.execute("SELECT id FROM chat_sessions").fetchall()
        if set(ordered) != {row["id"] for row in rows}:
            raise ValueError("会话列表已变化，请刷新后重试")
        for index, session_id in enumerate(ordered):
            c.execute("UPDATE chat_sessions SET sort_order=? WHERE id=?", (index, session_id))
        c.commit()
    return list_chat_sessions()


def delete_chat_session(session_id):
    with closing(get_conn()) as c:
        c.execute("DELETE FROM chat_messages WHERE session_id=?", (session_id,))
        c.execute("DELETE FROM workflow_runs WHERE session_id=?", (session_id,))
        turn_ids = [row["request_id"] for row in c.execute(
            "SELECT request_id FROM agent_turns WHERE session_id=?", (session_id,))]
        for request_id in turn_ids:
            c.execute("DELETE FROM agent_events WHERE request_id=?", (request_id,))
            c.execute("DELETE FROM agent_llm_calls WHERE request_id=?", (request_id,))
        c.execute("DELETE FROM agent_turns WHERE session_id=?", (session_id,))
        c.execute("DELETE FROM chat_attachments WHERE session_id=?", (session_id,))
        deleted = c.execute("DELETE FROM chat_sessions WHERE id=?", (session_id,)).rowcount
        c.commit()
    return bool(deleted)


def touch_chat_session(session_id, title=None):
    ts = now_iso()
    if title:
        ex("UPDATE chat_sessions SET updated_at=?, title=CASE "
           "WHEN title='新对话' OR title='' THEN ? ELSE title END WHERE id=?",
           (ts, title[:32], session_id))
    else:
        ex("UPDATE chat_sessions SET updated_at=? WHERE id=?", (ts, session_id))


def chat_messages(session_id, limit=80):
    rows = q("SELECT * FROM chat_messages WHERE session_id=? ORDER BY id DESC LIMIT ?",
             (session_id, limit))
    return list(reversed(rows))
