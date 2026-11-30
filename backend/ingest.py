# -*- coding: utf-8 -*-
"""消息入站统一管道：去重落库 → 分诊 → 日程/待办提取。
所有渠道（演示注入、IMAP 邮件、飞书 API、未来的本地只读微信）共用此管道，
保证分诊与防幻觉日程提取的行为完全一致。"""
import datetime
import json

import db
import triage


def _ts_base(ts):
    """消息自身的时间戳 → 相对时间短语的解析基准；两种历史格式都支持，认不出返回 None。"""
    value = str(ts or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def ingest(channel_key, conv_key, conv_title, sender, ts, text, dedup_key, account_key="",
           links=None, attachments=None, sender_id="", sender_avatar="", grp_hint=None, conn=None):
    """入站一条消息；conn 非空时复用调用方事务，否则保持逐语句独立提交。"""
    def query(sql, args=()):
        if conn is None:
            return db.q(sql, args)
        return [dict(row) for row in conn.execute(sql, args)]

    def execute(sql, args=()):
        if conn is None:
            return db.ex(sql, args)
        return conn.execute(sql, args).rowcount

    if conn is None:
        sender = db.sender_alias(channel_key, sender_id) or sender
    else:
        aliases = query("SELECT name FROM sender_aliases WHERE channel_key=? AND sender_id=?",
                        (channel_key, sender_id))
        sender = aliases[0]["name"] if aliases else sender

    now = db.now_iso()
    links_json = json.dumps(links or [], ensure_ascii=False)
    execute("INSERT OR IGNORE INTO messages(channel_key, account_key, conv_key, conv_title, "
            "sender, sender_id, sender_avatar, ts, text, grp, links, dedup_key, created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (channel_key, account_key, conv_key, conv_title, sender, sender_id, sender_avatar,
             ts, text, "", links_json, dedup_key, now))
    row = query("SELECT * FROM messages WHERE dedup_key=?", (dedup_key,))
    if not row:
        return None
    m = row[0]
    grp = grp_hint or triage.classify(m["text"], m["sender"])
    execute("UPDATE messages SET sender=?, sender_id=?, sender_avatar=?, text=?, grp=?, links=? WHERE id=?",
            (sender, sender_id, sender_avatar, text, grp, links_json, m["id"]))
    if channel_key == "feishu" and sender_id and sender and not sender.startswith(("ou_", "on_", "cli_")):
        execute("UPDATE messages SET sender=? WHERE channel_key='feishu' AND sender_id=?",
                (sender, sender_id))
        if sender_avatar:
            execute("UPDATE messages SET sender_avatar=? WHERE channel_key='feishu' AND sender_id=?",
                    (sender_avatar, sender_id))
    if attachments is not None:
        execute("DELETE FROM attachments WHERE message_id=?", (m["id"],))
        for attachment in attachments:
            execute("INSERT INTO attachments(message_id, filename, mime, size, storage_key, created_at) "
                    "VALUES(?,?,?,?,?,?)",
                    (m["id"], attachment["filename"], attachment["mime"], attachment["size"],
                     attachment["storage_key"], now))
    m = query("SELECT * FROM messages WHERE id=?", (m["id"],))[0]

    event = None
    if grp == "schedule":
        # 相对时间短语按消息自身的时刻解析：导入历史聊天记录不该造出将来的日程
        base = _ts_base(m["ts"])
        dt = triage.parse_time(m["text"], base=base)
        if dt:
            execute("INSERT OR IGNORE INTO schedule_events(title, start_at, "
                    "source_msg_id, status, dedup_key, created_at) VALUES(?,?,?,?,?,?)",
                    (triage.event_title(m["text"]), dt.strftime("%Y-%m-%d %H:%M"),
                     m["id"], "pending", f"msg:{m['id']}", now))
            rows = query("SELECT * FROM schedule_events WHERE source_msg_id=?", (m["id"],))
            event = rows[0] if rows else None
    elif grp == "todo":
        execute("INSERT OR IGNORE INTO todos(text, source_msg_id, created_at) "
                "VALUES(?,?,?)", (triage.event_title(m["text"]), m["id"], now))
    return m, grp, event
