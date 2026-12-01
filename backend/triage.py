# -*- coding: utf-8 -*-
"""智能分诊与会话摘要引擎：支持即时规则兜底 + LLM 异步结构化精分诊 + 会话级智能摘要。"""
import datetime
import json
import queue
import re
import threading
from email.header import decode_header, make_header

import db
import llm

GROUPS = {"todo": "待办", "schedule": "日程", "notice": "通知",
           "important": "重要", "chatter": "闲聊"}

CN_WD = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}

RE_MONTHDAY = re.compile(
    r"(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]?\s*(上午|下午|晚上|中午|凌晨|早)?\s*"
    r"(\d{1,2})\s*[点时:：]\s*(\d{1,2})?分?")
RE_WEEKDAY = re.compile(
    r"(?:本周|这周|下周)?\s*周([一二三四五六日天])\s*(上午|下午|晚上|中午|凌晨|晚|早)?\s*"
    r"(\d{1,2})\s*[点时:：]\s*(\d{1,2})?分?")
RE_TOMORROW = re.compile(
    r"(明|后)天\s*(上午|下午|晚上|中午|晚|早)?\s*(\d{1,2})\s*[点时:：]\s*(\d{1,2})?分?")
RE_TONIGHT = re.compile(r"(今|明)晚\s*(\d{1,2})\s*[点时]\s*(\d{1,2})?分?")
RE_TIME_HINT = re.compile(
    r"(\d{1,2}\s*[点时:：]|\d{1,2}\s*月\s*\d{1,2}|今天|明天|后天|今晚|明晚|本周|这周|下周|周[一二三四五六日天]|星期[一二三四五六日天]|上午|下午|晚上|中午|会议|日程|约|deadline|ddl|截止|\d{4}-\d{1,2}-\d{1,2})",
    re.I,
)
RE_ISO_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")

TODO_KW = ["交", "提交", "发给", "报一下", "回复", "给一下", "记得", "别忘了",
           "截止", "下班前", "之前要", "需要你", "处理下", "买一下", "安排",
           "@我", "发我", "给我发", "确认一下", "准备", "完成"]
NOTICE_KW = ["通知", "公告", "放假", "调休", "考勤", "停水", "停电"]
IMPORTANT_KW = ["领导", "老板", "紧急", "重要", "客户", "家长会", "面试", "评审", "报销",
                "@所有人", "@全体", "@all", "@_all", "@_user_"]

_TRIAGE_QUEUE = queue.Queue()
_QUEUED_IDS = set()
_QUEUE_LOCK = threading.Lock()
_WORKER_STOP = threading.Event()
_WORKER_THREAD = None
_WORKER_STATS = {"processed": 0, "llm_ok": 0, "failed": 0, "last_error": ""}


def _hour(h, mer):
    if mer in ("下午", "晚上", "晚") and h < 12:
        h += 12
    if mer == "中午" and h < 11:
        h = 12
    return h


def parse_time(text, base=None):
    """从自然语言里解析明确日期时间；无明确日期则返回 None（防幻觉：不猜）。"""
    base = base or datetime.datetime.now()
    base = base.replace(second=0, microsecond=0)

    m = RE_MONTHDAY.search(text)
    if m:
        mon, day, mer, h, mi = m.groups()
        mon, day, h = int(mon), int(day), int(h)
        mi = int(mi) if mi else 0
        if 1 <= mon <= 12 and 1 <= day <= 31 and h <= 23 and mi <= 59:
            h = _hour(h, mer)
            try:
                dt = base.replace(month=mon, day=day, hour=h, minute=mi)
            except ValueError:
                return None
            if (dt - base).total_seconds() < -30 * 86400:
                dt = dt.replace(year=dt.year + 1)
            return dt

    m = RE_WEEKDAY.search(text)
    if m:
        wd, mer, h, mi = m.groups()
        h = int(h)
        mi = int(mi) if mi else 0
        if h <= 23 and mi <= 59:
            h = _hour(h, mer)
            if text[:m.start()].endswith("下周"):
                next_monday = base - datetime.timedelta(days=base.weekday()) \
                    + datetime.timedelta(days=7)
                return (next_monday + datetime.timedelta(days=CN_WD[wd])) \
                    .replace(hour=h, minute=mi)
            days = (CN_WD[wd] - base.weekday()) % 7
            return (base + datetime.timedelta(days=days)).replace(hour=h, minute=mi)

    m = RE_TOMORROW.search(text)
    if m:
        which, mer, h, mi = m.groups()
        h = int(h)
        mi = int(mi) if mi else 0
        if h <= 23 and mi <= 59:
            h = _hour(h, mer)
            d = base + datetime.timedelta(days=1 if which == "明" else 2)
            return d.replace(hour=h, minute=mi)

    m = RE_TONIGHT.search(text)
    if m:
        which, h, mi = m.groups()
        h, mi = int(h), int(mi or 0)
        if h <= 23 and mi <= 59:
            d = base if which == "今" else base + datetime.timedelta(days=1)
            return d.replace(hour=(h if h >= 12 else h + 12), minute=mi)
    return None


def classify(text, sender=""):
    t = text or ""
    if parse_time(t):
        return "schedule"
    if any(k in t for k in TODO_KW):
        return "todo"
    if any(k in t for k in NOTICE_KW):
        return "notice"
    if any(k in t for k in IMPORTANT_KW) or (len(t) >= 10 and any(
            k in (sender or "") for k in ("领导", "老板", "老师", "班主任"))):
        return "important"
    return "chatter"


def _clean_title_text(text):
    try:
        value = str(make_header(decode_header(str(text or ""))))
    except (LookupError, UnicodeError, ValueError):
        value = str(text or "")
    value = value.replace("\\n", " ").replace("\x00", "").replace("\\", "")
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"^\s*\{?\s*['\"]title['\"]\s*:\s*['\"]", "", value, flags=re.I)
    value = value.rstrip("\\ \t\r\n'\"}")
    return re.sub(r"\s+", " ", value).strip()


def event_title(text, limit=24):
    t = _clean_title_text(text)
    for drop in ("提醒一下：", "各位家长：", "【会议邀约】", "【通知】",
                 "提醒我", "帮我", "记得", "麻烦"):
        t = t.replace(drop, "")
    t = t.strip() or "未命名事项"
    return (t[:limit] + "…") if len(t) > limit else t


def _parse_base_time(ts):
    raw = str(ts or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.datetime.strptime(raw[:19], fmt)
        except ValueError:
            continue
    return datetime.datetime.now()


def rule_triage(text, sender="", ts="", grp_hint=None):
    """规则结构化分诊：毫秒级同步执行，作为即时落库与离线兜底方案。"""
    base = _parse_base_time(ts)
    dt = parse_time(text or "", base=base)
    grp = grp_hint if grp_hint in GROUPS else classify(text, sender)
    reason_map = {
        "schedule": "规则识别到明确时间安排",
        "todo": "规则匹配到待办动作关键词",
        "notice": "规则匹配到通知公告关键词",
        "important": "规则匹配到重要发送人或关键词",
        "chatter": "规则判定为一般交流",
    }
    priority = "high" if grp in ("schedule", "important") else ("medium" if grp in ("todo", "notice") else "low")
    title = event_title(text)
    schedule_time = dt.strftime("%Y-%m-%d %H:%M") if (grp == "schedule" and dt) else None
    todo_text = title if grp == "todo" else None
    return {
        "mode": "rule",
        "grp": grp,
        "confidence": 0.65 if grp != "chatter" else 0.55,
        "reason": reason_map.get(grp, "规则分诊"),
        "priority": priority,
        "title": title,
        "schedule_time": schedule_time,
        "todo_text": todo_text,
        "action_items": [todo_text] if todo_text else [],
    }


def _validate_schedule_time(value, text):
    """防幻觉日程时间校验：必须格式合法，且原消息中必须存在时间线索。"""
    raw = str(value or "").strip()
    if not raw or not RE_ISO_DATETIME.match(raw):
        return None
    try:
        datetime.datetime.strptime(raw, "%Y-%m-%d %H:%M")
    except ValueError:
        return None
    if not RE_TIME_HINT.search(str(text or "")) and not parse_time(str(text or "")):
        return None
    return raw


def _normalize_triage_result(payload, text, sender="", ts=""):
    fallback = rule_triage(text, sender=sender, ts=ts)
    if not isinstance(payload, dict):
        return fallback
    grp = str(payload.get("grp") or "").strip().lower()
    if grp not in GROUPS:
        grp = fallback["grp"]
    try:
        confidence = float(payload.get("confidence", 0.85))
    except (TypeError, ValueError):
        confidence = 0.85
    confidence = round(max(0.0, min(1.0, confidence)), 2)
    priority = str(payload.get("priority") or "").strip().lower()
    if priority not in ("high", "medium", "low"):
        priority = fallback["priority"]
    reason = str(payload.get("reason") or "").strip()[:120] or fallback["reason"]
    title = event_title(payload.get("title") or text, limit=40)
    schedule_time = _validate_schedule_time(payload.get("schedule_time"), text)
    if grp == "schedule" and not schedule_time:
        # 尝试用规则时间解析补齐
        dt = parse_time(text or "", base=_parse_base_time(ts))
        schedule_time = dt.strftime("%Y-%m-%d %H:%M") if dt else None
    todo_text = str(payload.get("todo_text") or "").strip()[:120] or (title if grp == "todo" else None)
    raw_actions = payload.get("action_items")
    action_items = []
    if isinstance(raw_actions, list):
        action_items = [str(item).strip()[:120] for item in raw_actions if str(item).strip()][:5]
    if grp == "todo" and todo_text and todo_text not in action_items:
        action_items.insert(0, todo_text)
    return {
        "mode": "llm",
        "grp": grp,
        "confidence": confidence,
        "reason": reason,
        "priority": priority,
        "title": title,
        "schedule_time": schedule_time,
        "todo_text": todo_text,
        "action_items": action_items,
    }


def llm_triage_message(text, sender="", conv_title="", ts="", context_messages=None, model=None):
    """调用 LLM 对单条消息执行结构化分诊，失败时自动降级到规则分诊。"""
    if not llm.available(model):
        return rule_triage(text, sender=sender, ts=ts)
    base_dt = _parse_base_time(ts)
    ctx_lines = []
    for item in (context_messages or [])[-5:]:
        ctx_lines.append(f"[{item.get('ts', '')}] {item.get('sender', '')}: {str(item.get('text', ''))[:200]}")
    ctx_block = "\n".join(ctx_lines) if ctx_lines else "（无前置上下文）"
    prompt = (
        f"当前参考时间：{base_dt.strftime('%Y-%m-%d %H:%M')}（星期{'一二三四五六日'[base_dt.weekday()]}）\n"
        f"会话：{conv_title or '未知会话'}\n"
        f"近期上下文：\n{ctx_block}\n\n"
        f"待分诊消息：\n发送者：{sender or '未知'}\n时间：{ts or base_dt.strftime('%Y-%m-%d %H:%M')}\n"
        f"内容：{str(text or '')[:1500]}\n\n"
        "请只输出一个 JSON 对象，字段如下：\n"
        '{"grp":"todo|schedule|notice|important|chatter","confidence":0.9,'
        '"reason":"不超过30字的中文分诊依据","priority":"high|medium|low",'
        '"title":"简洁事项标题（不超过24字）",'
        '"schedule_time":"若原文有明确日期时间则为 YYYY-MM-DD HH:MM，否则为 null，严禁编造时间",'
        '"todo_text":"若是待办则为具体待办描述，否则为 null",'
        '"action_items":["需要跟进的行动项，可为空数组"]}'
    )
    messages = [
        {
            "role": "system",
            "content": (
                "你是聚光 FocusIn 的消息智能分诊引擎。将消息精准分类为 todo(待办)、schedule(日程)、"
                "notice(通知)、important(重要信息)、chatter(闲聊) 五类之一。"
                "严格遵循防幻觉原则：若原文没有明确时间信息，schedule_time 必须返回 null。"
                "仅输出合法 JSON，不要输出任何额外解释。"
            ),
        },
        {"role": "user", "content": prompt},
    ]
    parsed = llm.complete_json(messages, model=model, temperature=0.1, max_tokens=450)
    return _normalize_triage_result(parsed, text, sender=sender, ts=ts)


def _apply_triage_to_db(msg, result):
    """将结构化分诊结果写回 messages、schedule_events、todos 与 RAG 索引。"""
    now = db.now_iso()
    meta = {
        "priority": result["priority"],
        "title": result["title"],
        "schedule_time": result["schedule_time"],
        "todo_text": result["todo_text"],
        "action_items": result["action_items"],
    }
    status = "llm" if result["mode"] == "llm" else "rule"
    db.ex(
        "UPDATE messages SET grp=?, triage_status=?, triage_reason=?, triage_confidence=?, triage_meta=? "
        "WHERE id=?",
        (result["grp"], status, result["reason"], result["confidence"],
         json.dumps(meta, ensure_ascii=False), msg["id"]),
    )

    event = None
    if result["grp"] == "schedule" and result["schedule_time"]:
        existing_evt = db.q("SELECT * FROM schedule_events WHERE dedup_key=?", (f"msg:{msg['id']}",))
        if existing_evt:
            db.ex("UPDATE schedule_events SET title=?, start_at=? WHERE id=? AND status='pending'",
                  (result["title"], result["schedule_time"], existing_evt[0]["id"]))
        else:
            db.ex(
                "INSERT OR IGNORE INTO schedule_events(title, start_at, source_msg_id, status, dedup_key, created_at) "
                "VALUES(?,?,?,?,?,?)",
                (result["title"], result["schedule_time"], msg["id"], "pending", f"msg:{msg['id']}", now),
            )
        rows = db.q("SELECT * FROM schedule_events WHERE source_msg_id=?", (msg["id"],))
        event = rows[0] if rows else None
    elif result["grp"] == "todo":
        todo_text = result["todo_text"] or result["title"]
        existing_todo = db.q("SELECT id FROM todos WHERE source_msg_id=?", (msg["id"],))
        if existing_todo:
            db.ex("UPDATE todos SET text=? WHERE id=? AND done=0", (todo_text, existing_todo[0]["id"]))
        else:
            quadrant = "important_urgent" if result["priority"] == "high" else ""
            db.ex("INSERT INTO todos(text, source_msg_id, quadrant, created_at) VALUES(?,?,?,?)",
                  (todo_text, msg["id"], quadrant, now))

    updated = db.q("SELECT * FROM messages WHERE id=?", (msg["id"],))[0]
    try:
        import rag
        rag.index_message(updated, force=False)
    except Exception:  # noqa: BLE001
        pass
    return updated, event


def triage_message_by_id(message_id, model=None):
    """对指定消息 ID 执行 LLM 结构化分诊并写回数据库。"""
    rows = db.q("SELECT * FROM messages WHERE id=?", (message_id,))
    if not rows:
        return None
    msg = rows[0]
    context_rows = db.q(
        "SELECT sender, ts, text FROM messages "
        "WHERE channel_key=? AND account_key=? AND conv_key=? AND id < ? "
        "ORDER BY id DESC LIMIT 5",
        (msg["channel_key"], msg.get("account_key") or "", msg["conv_key"], msg["id"]),
    )
    context_rows = list(reversed(context_rows))
    try:
        result = llm_triage_message(
            msg["text"],
            sender=msg.get("sender") or "",
            conv_title=msg.get("conv_title") or "",
            ts=msg.get("ts") or "",
            context_messages=context_rows,
            model=model,
        )
        updated, event = _apply_triage_to_db(msg, result)
        return {"message": updated, "result": result, "event": event}
    except Exception as exc:  # noqa: BLE001
        db.ex("UPDATE messages SET triage_status='failed', triage_reason=? WHERE id=?",
              (f"LLM 分诊失败，已保留规则结果：{str(exc)[:80]}", msg["id"]))
        raise


def _worker_loop():
    while not _WORKER_STOP.is_set():
        try:
            message_id, model = _TRIAGE_QUEUE.get(timeout=0.5)
        except queue.Empty:
            continue
        try:
            if llm.available(model):
                res = triage_message_by_id(message_id, model=model)
                _WORKER_STATS["processed"] += 1
                if res and res["result"]["mode"] == "llm":
                    _WORKER_STATS["llm_ok"] += 1
            else:
                db.ex("UPDATE messages SET triage_status='rule' WHERE id=? AND triage_status='pending'",
                      (message_id,))
        except Exception as exc:  # noqa: BLE001
            _WORKER_STATS["processed"] += 1
            _WORKER_STATS["failed"] += 1
            _WORKER_STATS["last_error"] = str(exc)[:200]
        finally:
            with _QUEUE_LOCK:
                _QUEUED_IDS.discard(message_id)
            _TRIAGE_QUEUE.task_done()


def start_worker():
    global _WORKER_THREAD
    _WORKER_STOP.clear()
    if _WORKER_THREAD is None or not _WORKER_THREAD.is_alive():
        _WORKER_THREAD = threading.Thread(target=_worker_loop, name="focusin-triage-worker", daemon=True)
        _WORKER_THREAD.start()


def stop_worker():
    _WORKER_STOP.set()


def enqueue_async_triage(message_id, model=None):
    """将消息加入后台异步 LLM 分诊队列；无可用 LLM 时不入队。"""
    if not llm.available(model):
        return False
    start_worker()
    with _QUEUE_LOCK:
        if message_id in _QUEUED_IDS:
            return False
        _QUEUED_IDS.add(message_id)
    db.ex("UPDATE messages SET triage_status='pending' WHERE id=?", (message_id,))
    _TRIAGE_QUEUE.put((message_id, model))
    return True


def wait_idle(timeout=5.0):
    """等待异步分诊队列清空（主要用于测试与优雅停机）。"""
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with _QUEUE_LOCK:
            pending = len(_QUEUED_IDS)
        if pending == 0 and _TRIAGE_QUEUE.empty():
            return True
        time.sleep(0.05)
    return False


def run_batch_triage(limit=30, async_mode=True, only_unprocessed=True, model=None):
    """批量触发消息 LLM 结构化分诊。"""
    limit = max(1, min(int(limit or 30), 200))
    if only_unprocessed:
        rows = db.q(
            "SELECT id FROM messages WHERE COALESCE(triage_status,'rule') IN ('rule','failed') "
            "ORDER BY id DESC LIMIT ?",
            (limit,),
        )
    else:
        rows = db.q("SELECT id FROM messages ORDER BY id DESC LIMIT ?", (limit,))
    ids = [r["id"] for r in rows]
    if not llm.available(model):
        return {"ok": False, "mode": "rule", "queued": 0, "processed": 0,
                "reason": "未配置可用的 LLM 模型，当前保持规则分诊"}
    if async_mode:
        queued = sum(1 for mid in ids if enqueue_async_triage(mid, model=model))
        return {"ok": True, "mode": "async", "queued": queued, "total": len(ids)}
    done = 0
    failed = 0
    for mid in ids:
        try:
            triage_message_by_id(mid, model=model)
            done += 1
        except Exception:  # noqa: BLE001
            failed += 1
    return {"ok": True, "mode": "sync", "processed": done, "failed": failed, "total": len(ids)}


def worker_status():
    counts = {
        row["status"]: row["n"]
        for row in db.q("SELECT COALESCE(triage_status,'rule') AS status, COUNT(*) AS n "
                        "FROM messages GROUP BY COALESCE(triage_status,'rule')")
    }
    with _QUEUE_LOCK:
        queued = len(_QUEUED_IDS)
    return {
        "llm_available": llm.available(),
        "worker_alive": bool(_WORKER_THREAD and _WORKER_THREAD.is_alive()),
        "queued": queued,
        "counts": counts,
        "stats": dict(_WORKER_STATS),
    }


# ---------------- 会话摘要 ----------------

def _format_summary_row(row):
    if not row:
        return None
    def _loads(val):
        try:
            parsed = json.loads(val or "[]")
            return parsed if isinstance(parsed, list) else []
        except (TypeError, ValueError):
            return []
    return {
        "id": row["id"],
        "channel_key": row["channel_key"],
        "account_key": row.get("account_key") or "",
        "conv_key": row["conv_key"],
        "conv_title": row.get("conv_title") or "",
        "summary": row.get("summary") or "",
        "key_points": _loads(row.get("key_points_json")),
        "action_items": _loads(row.get("action_items_json")),
        "decisions": _loads(row.get("decisions_json")),
        "participants": _loads(row.get("participants_json")),
        "message_count": row.get("message_count") or 0,
        "last_msg_id": row.get("last_msg_id") or 0,
        "mode": row.get("mode") or "rule",
        "updated_at": row.get("updated_at") or "",
    }


def _rule_summarize_conversation(conv_title, rows):
    participants = list(dict.fromkeys(r["sender"] for r in rows if r.get("sender")))[:8]
    important = [r for r in rows if r.get("grp") in ("schedule", "todo", "important", "notice")]
    todos = [r for r in rows if r.get("grp") == "todo"]
    schedules = [r for r in rows if r.get("grp") == "schedule"]
    key_points = []
    for r in important[-5:]:
        label = GROUPS.get(r.get("grp"), "消息")
        snippet = re.sub(r"\s+", " ", str(r.get("text") or "")).strip()[:80]
        key_points.append(f"[{label}] {r.get('sender') or '成员'}：{snippet}")
    if not key_points and rows:
        for r in rows[-3:]:
            snippet = re.sub(r"\s+", " ", str(r.get("text") or "")).strip()[:80]
            key_points.append(f"{r.get('sender') or '成员'}：{snippet}")

    action_items = [event_title(r.get("text") or "", limit=48) for r in (todos + schedules)[-6:]]
    summary = (
        f"「{conv_title or '当前会话'}」近期共 {len(rows)} 条消息，"
        f"包含 {len(schedules)} 条日程、{len(todos)} 条待办、{len(important)} 条重点消息。"
    )
    if action_items:
        summary += f"优先关注：{action_items[0]}。"
    return {
        "summary": summary,
        "key_points": key_points[:6],
        "action_items": action_items[:6],
        "decisions": [],
        "participants": participants,
        "mode": "rule",
    }


def get_conversation_summary(channel_key, conv_key, account_key=""):
    rows = db.q(
        "SELECT * FROM conversation_summaries WHERE channel_key=? AND account_key=? AND conv_key=?",
        (channel_key, account_key or "", conv_key),
    )
    return _format_summary_row(rows[0]) if rows else None


def summarize_conversation(channel_key, conv_key, account_key="", force=False, model=None, max_messages=60):
    """生成或读取会话级结构化摘要（有 LLM 时走 LLM，否则自动降级为规则摘要）。"""
    account_key = account_key or ""
    rows = db.q(
        "SELECT * FROM messages WHERE channel_key=? AND account_key=? AND conv_key=? "
        "ORDER BY ts DESC, id DESC LIMIT ?",
        (channel_key, account_key, conv_key, max_messages),
    )
    if not rows:
        return None
    rows = list(reversed(rows))
    last_msg_id = max(r["id"] for r in rows)
    total_count = db.q(
        "SELECT COUNT(*) AS n FROM messages WHERE channel_key=? AND account_key=? AND conv_key=?",
        (channel_key, account_key, conv_key),
    )[0]["n"]
    conv_title = rows[-1].get("conv_title") or conv_key

    cached = get_conversation_summary(channel_key, conv_key, account_key)
    if cached and not force and cached["last_msg_id"] == last_msg_id and cached["message_count"] == total_count:
        return {**cached, "cached": True}

    result = None
    if llm.available(model):
        transcript = "\n".join(
            f"[{r.get('ts', '')}] {r.get('sender') or '成员'}（{GROUPS.get(r.get('grp'), '消息')}）："
            f"{str(r.get('text') or '').replace(chr(10), ' ')[:260]}"
            for r in rows
        )
        messages = [
            {
                "role": "system",
                "content": (
                    "你是聚光 FocusIn 的会话摘要助手。请基于提供的真实聊天记录输出简洁、准确的结构化 JSON 摘要，"
                    "不要编造消息中不存在的结论或待办。仅输出合法 JSON。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"会话名称：{conv_title}\n消息记录（共 {len(rows)} 条）：\n{transcript[:12000]}\n\n"
                    "请输出 JSON：\n"
                    '{"summary":"60-140字的一段核心总览","key_points":["3-6条关键信息"],'
                    '"action_items":["待办或需跟进事项"],"decisions":["已达成的结论或约定"],'
                    '"participants":["主要参与者"]}'
                ),
            },
        ]
        try:
            parsed = llm.complete_json(messages, model=model, temperature=0.2, max_tokens=700)
            summary_text = str(parsed.get("summary") or "").strip()[:400]
            if summary_text:
                def _list_field(key, limit=8):
                    val = parsed.get(key)
                    if not isinstance(val, list):
                        return []
                    return [str(x).strip()[:160] for x in val if str(x).strip()][:limit]
                participants = _list_field("participants", 10) or list(
                    dict.fromkeys(r["sender"] for r in rows if r.get("sender"))
                )[:8]
                result = {
                    "summary": summary_text,
                    "key_points": _list_field("key_points", 6),
                    "action_items": _list_field("action_items", 6),
                    "decisions": _list_field("decisions", 6),
                    "participants": participants,
                    "mode": "llm",
                }
        except Exception:  # noqa: BLE001
            result = None

    if result is None:
        result = _rule_summarize_conversation(conv_title, rows)

    now = db.now_iso()
    db.ex(
        "INSERT INTO conversation_summaries("
        "channel_key, account_key, conv_key, conv_title, summary, key_points_json, "
        "action_items_json, decisions_json, participants_json, message_count, last_msg_id, mode, updated_at"
        ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(channel_key, account_key, conv_key) DO UPDATE SET "
        "conv_title=excluded.conv_title, summary=excluded.summary, "
        "key_points_json=excluded.key_points_json, action_items_json=excluded.action_items_json, "
        "decisions_json=excluded.decisions_json, participants_json=excluded.participants_json, "
        "message_count=excluded.message_count, last_msg_id=excluded.last_msg_id, "
        "mode=excluded.mode, updated_at=excluded.updated_at",
        (
            channel_key, account_key, conv_key, conv_title, result["summary"],
            json.dumps(result["key_points"], ensure_ascii=False),
            json.dumps(result["action_items"], ensure_ascii=False),
            json.dumps(result["decisions"], ensure_ascii=False),
            json.dumps(result["participants"], ensure_ascii=False),
            total_count, last_msg_id, result["mode"], now,
        ),
    )
    saved = get_conversation_summary(channel_key, conv_key, account_key)
    return {**saved, "cached": False}
