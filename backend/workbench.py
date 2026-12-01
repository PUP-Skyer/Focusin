import datetime
import json

import db
import external_apps
import observability
import rag
import skills

SUBSCRIBED_MESSAGES = """EXISTS(SELECT 1 FROM subscriptions s WHERE s.active=1
  AND s.channel_key=m.channel_key AND s.account_key=m.account_key AND s.conv_key=m.conv_key)"""


def _message_trend():
    days = []
    for offset in range(6, -1, -1):
        day = (datetime.date.today() - datetime.timedelta(days=offset)).isoformat()
        days.append({"date": day[5:], "total": 0, "channels": {}})
    by_date = {day["date"]: day for day in days}
    rows = db.q(
        f"""SELECT substr(m.ts,1,10) day,c.key channel_key,c.name,COUNT(m.id) n
            FROM messages m LEFT JOIN channels c ON c.key=m.channel_key
            WHERE m.ts>=date('now','-6 day') AND {SUBSCRIBED_MESSAGES}
            GROUP BY day,c.key,c.name ORDER BY day""")
    for row in rows:
        bucket = by_date.get(str(row["day"] or "")[5:])
        if not bucket:
            continue
        key = row["channel_key"] or "other"
        bucket["channels"][key] = bucket["channels"].get(key, 0) + row["n"]
        bucket["total"] += row["n"]
    return days


def _recent_messages(limit=12):
    return db.q(
        f"""SELECT m.*,c.name channel_name FROM messages m
            LEFT JOIN channels c ON c.key=m.channel_key
            WHERE m.ts>=date('now','-30 day') AND {SUBSCRIBED_MESSAGES}
            ORDER BY m.ts DESC,m.id DESC LIMIT ?""", (limit,))


def _run_summary(value):
    try:
        events = json.loads(value or "[]")
    except (TypeError, ValueError):
        return ""
    if not isinstance(events, list):
        return ""
    done = next((event for event in events if isinstance(event, dict)
                 and event.get("type") == "done" and event.get("content")), None)
    if done:
        return str(done["content"])[:240]
    error = next((event for event in events if isinstance(event, dict)
                  and event.get("type") == "error"), None)
    if error:
        return str(error.get("message") or "执行失败")[:240]
    streamed = "".join(str(event.get("text") or "") for event in events
                       if isinstance(event, dict) and event.get("type") == "delta")
    return streamed[:240]


def _runs(limit=30):
    rows = db.q("SELECT * FROM workflow_runs ORDER BY created_at DESC LIMIT ?", (limit,))
    for row in rows:
        try:
            row["result"] = json.loads(row.get("result") or "{}")
        except (TypeError, ValueError):
            row["result"] = {}
    return rows


def overview():
    status_rows = db.q("SELECT status, COUNT(*) n FROM work_tasks GROUP BY status")
    status = {row["status"]: row["n"] for row in status_rows}
    days = []
    for offset in range(6, -1, -1):
        day = (datetime.date.today() - datetime.timedelta(days=offset)).isoformat()
        completed = db.q("SELECT COUNT(*) n FROM work_tasks WHERE status='completed' AND updated_at LIKE ?", (day + "%",))[0]["n"]
        failed = db.q("SELECT COUNT(*) n FROM work_tasks WHERE status='failed' AND updated_at LIKE ?", (day + "%",))[0]["n"]
        days.append({"date": day[5:], "completed": completed, "failed": failed})
    sources = [{"key": row["channel_key"], "name": row["name"], "count": row["n"]}
               for row in db.q("SELECT c.key channel_key,c.name,COUNT(m.id) n FROM channels c "
                               "LEFT JOIN messages m ON m.channel_key=c.key AND m.ts>=date('now','-6 day') "
                               f"AND {SUBSCRIBED_MESSAGES} GROUP BY c.key ORDER BY n DESC,c.key")]
    message_trend = _message_trend()
    message_stats = {
        "today": message_trend[-1]["total"],
        "week": sum(item["total"] for item in message_trend),
        "important": db.q(
            f"SELECT COUNT(*) n FROM messages m WHERE m.ts>=date('now','-6 day') "
            f"AND (m.star=1 OR m.grp='important') AND {SUBSCRIBED_MESSAGES}")[0]["n"],
        "conversations": db.q(
            f"SELECT COUNT(DISTINCT m.channel_key||'|'||m.account_key||'|'||m.conv_key) n "
            f"FROM messages m WHERE m.ts>=date('now','-6 day') AND {SUBSCRIBED_MESSAGES}")[0]["n"],
        "subscriptions": db.q("SELECT COUNT(*) n FROM subscriptions WHERE active=1")[0]["n"],
        "latest_at": db.q(
            f"SELECT MAX(m.ts) value FROM messages m WHERE {SUBSCRIBED_MESSAGES}")[0]["value"] or ""
    }
    return {
        "stats": {
            "pending": status.get("awaiting_authorization", 0),
            "running": status.get("running", 0) + status.get("waiting_approval", 0),
            "completed_today": days[-1]["completed"],
            "failed": status.get("failed", 0),
            "review": status.get("review", 0),
            "automations": db.q("SELECT COUNT(*) n FROM automations WHERE enabled=1")[0]["n"],
            "runs_today": db.q("SELECT COUNT(*) n FROM workflow_runs WHERE created_at LIKE ?", (datetime.date.today().isoformat() + "%",))[0]["n"],
            "todos": db.q("SELECT COUNT(*) n FROM todos WHERE done=0")[0]["n"]
        },
        "trend": days,
        "sources": sources,
        "message_stats": message_stats,
        "message_trend": message_trend,
        "recent_messages": _recent_messages(),
        "workflows": [{"id": row["workflow_id"], "runs": row["n"]} for row in db.q(
            "SELECT workflow_id,COUNT(*) n FROM workflow_runs WHERE created_at>=date('now','-6 day') GROUP BY workflow_id ORDER BY n DESC")],
        "recent_runs": _runs(8),
        "recent_tasks": db.q("SELECT id,title,status,updated_at FROM work_tasks ORDER BY updated_at DESC LIMIT 6"),
        "upcoming": db.q("SELECT e.id,e.title,e.start_at,e.status FROM schedule_events e "
                         "LEFT JOIN messages m ON m.id=e.source_msg_id WHERE e.status!='dismissed' "
                         "AND e.start_at>=? AND (e.source_msg_id IS NULL OR EXISTS(SELECT 1 FROM subscriptions s "
                         "WHERE s.active=1 AND s.channel_key=m.channel_key "
                         "AND s.account_key=m.account_key AND s.conv_key=m.conv_key)) "
                         "ORDER BY e.start_at LIMIT 5", (datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),))
    }


def insights(days=7, query="", status="", skill_id=""):
    days = max(1, min(int(days or 7), 90))
    query = str(query or "").strip()[:120]
    since = (datetime.date.today() - datetime.timedelta(days=days - 1)).isoformat()
    where = ["t.created_at>=?"]
    params = [since]
    if query:
        where.append("(s.title LIKE ? OR EXISTS(SELECT 1 FROM chat_messages m WHERE m.session_id=t.session_id AND m.content LIKE ?))")
        params.extend(["%" + query + "%", "%" + query + "%"])
    if status:
        where.append("t.status=?")
        params.append(status)
    if skill_id:
        where.append("t.skill_id=?")
        params.append(skill_id)
    turns = db.q("SELECT t.*,s.title FROM agent_turns t LEFT JOIN chat_sessions s ON s.id=t.session_id WHERE "
                 + " AND ".join(where) + " ORDER BY t.created_at DESC,t.request_id DESC LIMIT 500", params)
    request_ids = [turn["request_id"] for turn in turns]
    calls = []
    events = []
    if request_ids:
        marks = ",".join("?" for _ in request_ids)
        calls = db.q(f"SELECT * FROM agent_llm_calls WHERE request_id IN ({marks})", request_ids)
        events = db.q(f"SELECT * FROM agent_events WHERE request_id IN ({marks})", request_ids)
    reported = [call for call in calls if call.get("input_tokens") is not None or call.get("output_tokens") is not None]
    input_tokens = sum(call.get("input_tokens") or 0 for call in reported) if reported else None
    output_tokens = sum(call.get("output_tokens") or 0 for call in reported) if reported else None
    cached_tokens = sum(call.get("cached_input_tokens") or 0 for call in reported) if reported else None
    ttft = [call["ttft_ms"] for call in calls if call.get("ttft_ms") is not None]
    durations = [call["duration_ms"] for call in calls if call.get("duration_ms") is not None]
    tool_events = [event for event in events if event["type"] == "tool_start"]
    completed = sum(1 for turn in turns if turn["status"] == "completed")
    date_keys = [(datetime.date.today() - datetime.timedelta(days=offset)).isoformat()
                 for offset in range(days - 1, -1, -1)]
    trend = [{"date": day, "label": day[5:], "runs": 0, "completed": 0, "failed": 0,
              "input_tokens": 0, "output_tokens": 0, "usage_reported": False} for day in date_keys]
    trend_by_date = {item["date"]: item for item in trend}
    for turn in turns:
        item = trend_by_date.get(str(turn["created_at"] or "")[:10])
        if not item:
            continue
        item["runs"] += 1
        if turn["status"] == "completed":
            item["completed"] += 1
        elif turn["status"] == "failed":
            item["failed"] += 1
    for call in calls:
        item = trend_by_date.get(str(call["created_at"] or "")[:10])
        if not item:
            continue
        if call.get("input_tokens") is not None or call.get("output_tokens") is not None:
            item["usage_reported"] = True
            item["input_tokens"] += call.get("input_tokens") or 0
            item["output_tokens"] += call.get("output_tokens") or 0
    tool_counts = {}
    for event in tool_events:
        name = event.get("name") or "unknown"
        tool_counts[name] = tool_counts.get(name, 0) + 1
    skill_counts = {}
    for turn in turns:
        key = turn.get("skill_id") or "general"
        skill_counts[key] = skill_counts.get(key, 0) + 1
    heatmap = []
    for day in date_keys:
        counts = [0] * 24
        for turn in turns:
            if str(turn["created_at"] or "")[:10] == day:
                try:
                    counts[int(turn["created_at"][11:13])] += 1
                except (ValueError, IndexError):
                    pass
        heatmap.append({"date": day, "hours": counts})
    sessions = []
    for session in db.q("SELECT * FROM chat_sessions ORDER BY sort_order,updated_at DESC"):
        related = [turn for turn in turns if turn["session_id"] == session["id"]]
        if query and not related and query not in str(session.get("title") or ""):
            continue
        latest = related[0] if related else None
        preview = db.q("SELECT content FROM chat_messages WHERE session_id=? AND role='user' "
                       "ORDER BY id DESC LIMIT 1", (session["id"],))
        sessions.append({"id": session["id"], "title": session["title"], "updated_at": session["updated_at"],
                         "runs": len(related), "status": latest["status"] if latest else "idle",
                         "model": latest["model"] if latest else "", "skill_id": latest["skill_id"] if latest else "",
                         "last_run_id": latest["request_id"] if latest else "",
                         "preview": str(preview[0]["content"] or "")[:120] if preview else ""})
    return {
        "range_days": days, "filters": {"query": query, "status": status, "skill_id": skill_id},
        "stats": {"sessions": len(sessions), "runs": len(turns), "completed": completed,
                  "failed": sum(1 for turn in turns if turn["status"] == "failed"),
                  "running": sum(1 for turn in turns if turn["status"] == "running"),
                  "tool_calls": len(tool_events), "input_tokens": input_tokens,
                  "output_tokens": output_tokens, "cached_input_tokens": cached_tokens,
                  "cache_hit_rate": round(cached_tokens / input_tokens * 100, 1)
                  if input_tokens else None,
                  "usage_reported": bool(reported), "usage_calls": len(reported), "llm_calls": len(calls),
                  "avg_ttft_ms": round(sum(ttft) / len(ttft)) if ttft else None,
                  "avg_model_ms": round(sum(durations) / len(durations)) if durations else None,
                  "success_rate": round(completed / len(turns) * 100, 1) if turns else None},
        "trend": trend, "tools": [{"name": key, "count": value} for key, value in
                                  sorted(tool_counts.items(), key=lambda item: item[1], reverse=True)],
        "skills": [{"id": key, "title": skills.get(key)["title"] if skills.get(key) else "通用对话",
                    "count": value} for key, value in sorted(skill_counts.items(), key=lambda item: item[1], reverse=True)],
        "skill_catalog": skills.catalog(), "heatmap": heatmap, "sessions": sessions,
        "latest": observability.turn_detail(turns[0]["request_id"]) if turns else None,
        "notice": "Token、缓存与耗时仅统计模型实际返回值；未上报的用量保持为空。上下文字符不等于 Token。"
    }


def employees():
    profiles = db.q("""SELECT p.*,COUNT(r.id) runs,
        COALESCE(SUM(CASE WHEN r.status='completed' THEN 1 ELSE 0 END),0) completed,
        COALESCE(SUM(CASE WHEN r.status='failed' THEN 1 ELSE 0 END),0) failed,
        MAX(r.updated_at) last_run_at,
        (SELECT latest.status FROM agent_runs latest WHERE latest.agent_id=p.id
         ORDER BY latest.id DESC LIMIT 1) latest_status
        FROM agent_profiles p LEFT JOIN agent_runs r ON r.agent_id=p.id
        GROUP BY p.id ORDER BY p.id DESC""")
    detected_apps = {item["key"] for item in external_apps.catalog() if item["detected"]}
    for profile in profiles:
        profile["success_rate"] = round(profile["completed"] / profile["runs"] * 100) if profile["runs"] else 0
        automations = db.q("SELECT * FROM automations WHERE agent_id=? ORDER BY id DESC", (profile["id"],))
        for automation in automations:
            try:
                automation["weekdays"] = json.loads(automation.get("weekdays") or "[]")
            except (TypeError, ValueError):
                automation["weekdays"] = []
        profile["automations"] = automations
        profile["next_run_at"] = next((item["next_run_at"] for item in automations
                                       if item["enabled"] and item["next_run_at"]), "")
        profile["integration_detected"] = not profile.get("integration_key") or profile["integration_key"] in detected_apps
    runs = db.q("""SELECT r.*,p.name agent_name,p.role agent_role
        FROM agent_runs r JOIN agent_profiles p ON p.id=r.agent_id
        ORDER BY r.id DESC LIMIT 50""")
    for run in runs:
        run["summary"] = _run_summary(run.get("result"))
    today = datetime.date.today().isoformat()
    return {
        "employees": profiles,
        "runs": runs,
        "automations": db.q("SELECT * FROM automations ORDER BY id DESC LIMIT 20"),
        "stats": {
            "total": len(profiles),
            "running": db.q("SELECT COUNT(*) n FROM agent_runs WHERE status='running'")[0]["n"],
            "completed_today": db.q(
                "SELECT COUNT(*) n FROM agent_runs WHERE status='completed' AND updated_at LIKE ?",
                (today + "%",))[0]["n"],
            "attention": sum(1 for item in profiles if item["latest_status"] == "failed"),
            "enabled_automations": db.q("SELECT COUNT(*) n FROM automations WHERE enabled=1")[0]["n"]
        }
    }


def assets():
    attachments = db.q("SELECT id,session_id,name,relative_path,mime,size,kind,group_key,created_at "
                       "FROM chat_attachments ORDER BY id DESC LIMIT 200")
    for item in attachments:
        item["size"] = int(item.get("size") or 0)
    return {"drafts": db.q("SELECT * FROM drafts ORDER BY id DESC LIMIT 100"), "attachments": attachments}


def search_knowledge(query, limit=20):
    query = str(query or "").strip()[:200]
    if not query:
        return []
    limit = max(1, min(limit, 50))
    hits = rag.search_knowledge(query, limit=limit)
    if hits:
        return hits
    # 若存在尚未进入 RAG 索引的记录，增量同步后再检索一次
    rag.sync_all(force=False)
    hits = rag.search_knowledge(query, limit=limit)
    if hits:
        return hits
    # 极端短词/符号兜底
    pattern = "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    local = db.q("SELECT id,title,source,created_at,substr(content,1,360) excerpt,'document' kind "
                 "FROM knowledge_docs WHERE title LIKE ? ESCAPE '\\' OR content LIKE ? ESCAPE '\\' "
                 "ORDER BY id DESC LIMIT ?", (pattern, pattern, limit))
    external = db.q("SELECT i.id,i.title,s.name source,i.updated_at created_at,"
                    "substr(i.content,1,360) excerpt,i.kind FROM knowledge_items i "
                    "JOIN knowledge_sources s ON s.id=i.source_id AND s.active=1 "
                    "WHERE i.kind IN ('markdown','text','ima-document') AND "
                    "(i.title LIKE ? ESCAPE '\\' OR i.content LIKE ? ESCAPE '\\') "
                    "ORDER BY i.updated_at DESC,i.id DESC LIMIT ?", (pattern, pattern, limit))
    return (local + external)[:limit]
