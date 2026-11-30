import json
import re

import requests

import db

PRESETS = [
    {"key": "deepseek", "name": "DeepSeek", "base_url": "https://api.deepseek.com/v1",
     "models": ["deepseek-chat", "deepseek-reasoner"], "docs": "OpenAI 兼容"},
    {"key": "qwen", "name": "通义千问", "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
     "models": ["qwen-plus", "qwen-max", "qwen-turbo"], "docs": "百炼兼容模式"},
    {"key": "zhipu", "name": "智谱 GLM", "base_url": "https://open.bigmodel.cn/api/paas/v4",
     "models": ["glm-4-plus", "glm-4-flash"], "docs": "OpenAI 兼容"},
    {"key": "moonshot", "name": "月之暗面", "base_url": "https://api.moonshot.cn/v1",
     "models": ["kimi-k2-0905-preview", "moonshot-v1-32k"], "docs": "OpenAI 兼容"},
    {"key": "siliconflow", "name": "硅基流动", "base_url": "https://api.siliconflow.cn/v1",
     "models": ["Qwen/Qwen3-32B", "deepseek-ai/DeepSeek-V3.2"], "docs": "OpenAI 兼容"},
    {"key": "openrouter", "name": "OpenRouter", "base_url": "https://openrouter.ai/api/v1",
     "models": ["openai/gpt-5", "anthropic/claude-sonnet-4.5"], "docs": "OpenAI 兼容"},
    {"key": "volcengine", "name": "火山方舟", "base_url": "https://ark.cn-beijing.volces.com/api/v3",
     "models": [], "docs": "填写推理接入点或模型 ID"},
    {"key": "openai", "name": "OpenAI", "base_url": "https://api.openai.com/v1",
     "models": ["gpt-5", "gpt-4.1-mini"], "docs": "OpenAI 兼容"},
    {"key": "gemini", "name": "Google Gemini", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
     "models": ["gemini-2.5-pro", "gemini-2.5-flash"], "docs": "OpenAI 兼容入口"},
    {"key": "xai", "name": "xAI Grok", "base_url": "https://api.x.ai/v1",
     "models": ["grok-4", "grok-3-mini"], "docs": "OpenAI 兼容"},
    {"key": "minimax", "name": "MiniMax", "base_url": "https://api.minimaxi.com/v1",
     "models": ["MiniMax-M2", "MiniMax-M2.1"], "docs": "OpenAI 兼容"},
    {"key": "stepfun", "name": "阶跃星辰", "base_url": "https://api.stepfun.com/v1",
     "models": ["step-3", "step-2-mini"], "docs": "OpenAI 兼容"},
    {"key": "groq", "name": "Groq", "base_url": "https://api.groq.com/openai/v1",
     "models": ["llama-3.3-70b-versatile"], "docs": "OpenAI 兼容"},
    {"key": "together", "name": "Together AI", "base_url": "https://api.together.xyz/v1",
     "models": [], "docs": "OpenAI 兼容"},
    {"key": "fireworks", "name": "Fireworks", "base_url": "https://api.fireworks.ai/inference/v1",
     "models": [], "docs": "OpenAI 兼容"},
    {"key": "nvidia", "name": "NVIDIA NIM", "base_url": "https://integrate.api.nvidia.com/v1",
     "models": [], "docs": "OpenAI 兼容"},
    {"key": "modelscope", "name": "魔搭 ModelScope", "base_url": "https://api-inference.modelscope.cn/v1",
     "models": [], "docs": "OpenAI 兼容"},
    {"key": "vercel", "name": "Vercel AI Gateway", "base_url": "https://ai-gateway.vercel.sh/v1",
     "models": [], "docs": "OpenAI 兼容"},
    {"key": "custom", "name": "自定义供应商", "base_url": "", "models": [], "docs": "任何 OpenAI 兼容接口"}
]


def presets():
    return PRESETS


def _models(raw):
    try:
        values = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return []
    if not isinstance(values, list):
        return []
    return list(dict.fromkeys(str(value).strip()[:120] for value in values if str(value).strip()))[:100]


def _public(row, include_key=False):
    if not row:
        return None
    item = {key: row[key] for key in ("id", "name", "base_url", "default_model", "is_default", "created_at", "updated_at")}
    item["models"] = _models(row.get("models_json"))
    item["has_key"] = bool(row.get("api_key"))
    if include_key:
        item["api_key"] = row.get("api_key") or ""
    return item


def migrate_legacy():
    marker = "llm_providers_migrated"
    if db.q("SELECT 1 FROM llm_providers LIMIT 1") or db.get_setting(marker, "") == "1":
        return False
    base_url = db.get_setting("llm_base_url", "").strip()
    if not re.match(r"^https?://[^\s/]+", base_url):
        db.set_setting(marker, "1")
        return False
    legacy_model = db.get_setting("llm_model", "").strip()[:120]
    models = [item.strip()[:120] for item in re.split(r"[\n,，]+", db.get_setting("llm_models", ""))
              if item.strip()][:100]
    if legacy_model and legacy_model not in models:
        models.insert(0, legacy_model)
    provider_id = db.insert("INSERT INTO llm_providers(name,base_url,api_key,models_json,default_model,is_default,created_at,updated_at) "
                           "VALUES(?,?,?,?,?,1,?,?)", ("已迁移的默认供应商", base_url.rstrip("/"),
                           db.get_setting("llm_api_key", ""), json.dumps(models, ensure_ascii=False),
                           legacy_model, db.now_iso(), db.now_iso()))
    _set_default(provider_id)
    db.set_setting(marker, "1")
    return True


def list_providers():
    return [_public(row) for row in db.q("SELECT * FROM llm_providers ORDER BY is_default DESC, id")]


def get_provider(provider_id, include_key=False):
    rows = db.q("SELECT * FROM llm_providers WHERE id=?", (provider_id,))
    return _public(rows[0], include_key) if rows else None


def _set_default(provider_id):
    with db.closing(db.get_conn()) as conn:
        conn.execute("UPDATE llm_providers SET is_default=CASE WHEN id=? THEN 1 ELSE 0 END", (provider_id,))
        conn.commit()


def set_default(provider_id):
    if not get_provider(provider_id):
        raise ValueError("供应商不存在")
    _set_default(provider_id)


def save_provider(payload, provider_id=None):
    name = str(payload.get("name") or "").strip()[:60]
    base_url = str(payload.get("base_url") or "").strip().rstrip("/")
    default_model = str(payload.get("default_model") or "").strip()[:120]
    if not name:
        raise ValueError("请填写供应商名称")
    if not re.match(r"^https?://[^\s/]+", base_url):
        raise ValueError("Base URL 必须以 http:// 或 https:// 开头")
    models = payload.get("models") or []
    if isinstance(models, str):
        models = re.split(r"[\n,，]+", models)
    if not isinstance(models, list):
        raise ValueError("模型列表格式不正确")
    models = _models(json.dumps(models, ensure_ascii=False))
    api_key = str(payload.get("api_key") or "").strip()[:4096]
    if provider_id:
        current = get_provider(provider_id, True)
        if not current:
            raise ValueError("供应商不存在")
        if not api_key:
            api_key = current["api_key"]
        db.ex("UPDATE llm_providers SET name=?,base_url=?,api_key=?,models_json=?,default_model=?,updated_at=? WHERE id=?",
              (name, base_url, api_key, json.dumps(models, ensure_ascii=False), default_model, db.now_iso(), provider_id))
    else:
        provider_id = db.insert("INSERT INTO llm_providers(name,base_url,api_key,models_json,default_model,is_default,created_at,updated_at) "
                                "VALUES(?,?,?,?,?,0,?,?)", (name, base_url, api_key,
                                json.dumps(models, ensure_ascii=False), default_model, db.now_iso(), db.now_iso()))
    if payload.get("is_default") or not db.q("SELECT 1 FROM llm_providers WHERE is_default=1 AND id!=?", (provider_id,)):
        _set_default(provider_id)
    return get_provider(provider_id)


def delete_provider(provider_id):
    if not get_provider(provider_id):
        raise ValueError("供应商不存在")
    with db.closing(db.get_conn()) as conn:
        was_default = conn.execute("SELECT is_default FROM llm_providers WHERE id=?", (provider_id,)).fetchone()[0]
        conn.execute("DELETE FROM llm_providers WHERE id=?", (provider_id,))
        if was_default:
            remaining = conn.execute("SELECT id FROM llm_providers ORDER BY id LIMIT 1").fetchone()
            if remaining:
                conn.execute("UPDATE llm_providers SET is_default=1 WHERE id=?", (remaining[0],))
        conn.commit()


def resolve_config(model=""):
    rows = db.q("SELECT * FROM llm_providers")
    if not rows:
        return {"base_url": db.get_setting("llm_base_url", ""),
                "api_key": db.get_setting("llm_api_key", ""),
                "model": model or db.get_setting("llm_model", ""), "provider_id": None}
    chosen = next((row for row in rows if row["is_default"]), rows[0])
    if model:
        chosen = next((row for row in rows if model in _models(row.get("models_json")) or model == row["default_model"]), chosen)
    return {"base_url": chosen["base_url"], "api_key": chosen["api_key"] or "",
            "model": model or chosen["default_model"], "provider_id": chosen["id"]}


def provider_config(model="", provider_id=None):
    if provider_id:
        row = get_provider(provider_id, True)
        if not row:
            raise ValueError("供应商不存在")
        return {"base_url": row["base_url"], "api_key": row["api_key"],
                "model": model or row["default_model"], "provider_id": row["id"]}
    return resolve_config(model)


def catalog():
    result = []
    for row in db.q("SELECT * FROM llm_providers ORDER BY is_default DESC, id"):
        models = _models(row.get("models_json"))
        if row["default_model"] and row["default_model"] not in models:
            models.insert(0, row["default_model"])
        result.append({**_public(row), "api_key": row.get("api_key") or "", "models": models})
    if not result:
        legacy = db.get_setting("llm_model", "")
        models = [item.strip()[:120] for item in re.split(r"[\n,，]+", db.get_setting("llm_models", "")) if item.strip()]
        if legacy and legacy not in models:
            models.insert(0, legacy)
        result.append({"id": None, "name": "默认模型", "base_url": db.get_setting("llm_base_url", ""),
                       "api_key": db.get_setting("llm_api_key", ""), "models": models, "default_model": legacy, "is_default": True,
                       "has_key": bool(db.get_setting("llm_api_key", "")), "created_at": "", "updated_at": ""})
    return result


def discover_models(base_url, api_key):
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    response = requests.get(base_url.rstrip("/") + "/models", headers=headers, timeout=(3, 8))
    response.raise_for_status()
    models = [str(item.get("id") or "").strip()[:120] for item in response.json().get("data", [])]
    return list(dict.fromkeys(model for model in models if model))[:200]


def list_models():
    result = []
    for provider in catalog():
        models = list(provider["models"])
        if provider["has_key"] and provider["base_url"]:
            try:
                response = requests.get(
                    provider["base_url"].rstrip("/") + "/models",
                    headers={"Authorization": f"Bearer {provider['api_key']}"}, timeout=(3, 6))
                response.raise_for_status()
                models.extend(item["id"] for item in response.json().get("data", []) if item.get("id"))
            except (requests.RequestException, ValueError, KeyError):
                pass
        result.extend(models)
    return list(dict.fromkeys(result))
