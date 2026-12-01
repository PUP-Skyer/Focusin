# -*- coding: utf-8 -*-
"""核心 AI 能力升级综合测试：PDF/Word/Excel 解析、FTS5+向量混合 RAG、LLM 异步结构化分诊与会话摘要。"""
import io
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path

import pytest

BACKEND_DIR = str(Path(__file__).resolve().parents[1])
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

TEMP_DIR = tempfile.TemporaryDirectory(prefix="focusin-ai-upgrade-")
os.environ["FOCUSIN_DB"] = os.path.join(TEMP_DIR.name, "test.db")
os.environ["FOCUSIN_UPLOADS"] = os.path.join(TEMP_DIR.name, "uploads")

import agent  # noqa: E402
import db  # noqa: E402
import doc_parser  # noqa: E402
import ingest  # noqa: E402
import knowledge  # noqa: E402
import llm  # noqa: E402
import rag  # noqa: E402
import triage  # noqa: E402
import uploads  # noqa: E402
import workbench  # noqa: E402
import workspace  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    db.reset()
    yield
    triage.wait_idle(timeout=2.0)


def _create_sample_pdf(path: Path):
    import fitz

    doc = fitz.open()
    page1 = doc.new_page()
    page1.insert_text((72, 72), "FocusIn Q4 Architecture Report\nHybrid RAG with FTS5 and Vector Search")
    page2 = doc.new_page()
    page2.insert_text((72, 72), "Page 2 Budget Summary: Total 128000 RMB approved.")
    doc.save(str(path))
    doc.close()


def _create_sample_docx(path: Path):
    from docx import Document

    doc = Document()
    doc.add_heading("项目里程碑计划", level=1)
    doc.add_paragraph("本季度优先升级 AI 混合检索与异步结构化分诊。")
    table = doc.add_table(rows=2, cols=3)
    table.rows[0].cells[0].text = "模块"
    table.rows[0].cells[1].text = "负责人"
    table.rows[0].cells[2].text = "状态"
    table.rows[1].cells[0].text = "混合RAG引擎"
    table.rows[1].cells[1].text = "张工"
    table.rows[1].cells[2].text = "已完成"
    doc.save(str(path))


def _create_sample_xlsx(path: Path):
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="预算明细" sheetId="1" r:id="rId1"/></sheets>'
        '</workbook>'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        '</Relationships>'
    )
    shared_strings_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="4" uniqueCount="4">'
        '<si><t>科目</t></si>'
        '<si><t>金额</t></si>'
        '<si><t>云端算力</t></si>'
        '<si><t>向量检索优化</t></si>'
        '</sst>'
    )
    sheet1_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetData>'
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
        '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>35000</v></c></row>'
        '<row r="3"><c r="A3" t="s"><v>3</v></c><c r="B3"><v>18000</v></c></row>'
        '</sheetData>'
        '</worksheet>'
    )
    with zipfile.ZipFile(str(path), "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        zf.writestr("xl/sharedStrings.xml", shared_strings_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1_xml)


def test_pdf_docx_xlsx_document_parsing(tmp_path):
    pdf_path = tmp_path / "report.pdf"
    docx_path = tmp_path / "plan.docx"
    xlsx_path = tmp_path / "budget.xlsx"
    _create_sample_pdf(pdf_path)
    _create_sample_docx(docx_path)
    _create_sample_xlsx(xlsx_path)

    pdf_res = doc_parser.extract_text(pdf_path)
    assert pdf_res["ok"] is True
    assert pdf_res["kind"] == "pdf"
    assert "Hybrid RAG" in pdf_res["text"]
    assert "128000" in pdf_res["text"]
    assert pdf_res["meta"]["pages"] == 2

    docx_res = doc_parser.extract_text(docx_path)
    assert docx_res["ok"] is True
    assert docx_res["kind"] == "docx"
    assert "项目里程碑计划" in docx_res["text"]
    assert "| 混合RAG引擎 | 张工 | 已完成 |" in docx_res["text"]

    # 验证 XML 兜底引擎也能独立解析 Word
    xml_fallback = doc_parser._extract_docx_xml_fallback(docx_path, 50000)
    assert xml_fallback["ok"] is True
    assert "混合RAG引擎" in xml_fallback["text"]

    xlsx_res = doc_parser.extract_text(xlsx_path)
    assert xlsx_res["ok"] is True
    assert xlsx_res["kind"] == "xlsx"
    assert "## 工作表：预算明细" in xlsx_res["text"]
    assert "| 云端算力 | 35000 |" in xlsx_res["text"]
    assert "| 向量检索优化 | 18000 |" in xlsx_res["text"]


def test_uploads_knowledge_workspace_support_office_and_pdf(tmp_path):
    pdf_path = tmp_path / "spec.pdf"
    docx_path = tmp_path / "notes.docx"
    xlsx_path = tmp_path / "sheet.xlsx"
    _create_sample_pdf(pdf_path)
    _create_sample_docx(docx_path)
    _create_sample_xlsx(xlsx_path)

    # 1) 聊天附件上传 + 解析 + 附件 RAG 检索
    saved = uploads.save_uploads("sess-doc-1", [
        ("notes.docx", io.BytesIO(docx_path.read_bytes())),
        ("sheet.xlsx", io.BytesIO(xlsx_path.read_bytes())),
        ("spec.pdf", io.BytesIO(pdf_path.read_bytes())),
    ])
    assert len(saved["attachments"]) == 3
    ids = [item["id"] for item in saved["attachments"]]

    docx_text = uploads.read_attachment_text(ids[0], "sess-doc-1")
    assert "混合RAG引擎" in docx_text
    xlsx_text = uploads.read_attachment_text(ids[1], "sess-doc-1")
    assert "云端算力" in xlsx_text
    pdf_text = uploads.read_attachment_text(ids[2], "sess-doc-1")
    assert "128000" in pdf_text

    ctx = uploads.build_context(ids, "sess-doc-1")
    assert "云端算力" in ctx and "混合RAG引擎" in ctx

    # Agent 工具检索会话附件
    att_hit = agent.t_search_attachments({"query": "云端算力 35000"}, {"session_id": "sess-doc-1"})
    assert "sheet.xlsx" in att_hit and "35000" in att_hit

    # 2) 本地知识库目录同步支持 PDF/DOCX/XLSX 并可被混合 RAG 检索
    src = knowledge.add_source("local", "项目文档库", str(tmp_path))
    assert src["count"] == 3
    kb_hits = workbench.search_knowledge("预算明细 云端算力")
    assert kb_hits
    assert any("预算明细" in h["excerpt"] or "云端算力" in h["excerpt"] for h in kb_hits)

    # 3) 授权工作区读取 DOCX
    ws = workspace.grant_workspace(str(tmp_path), access="read")
    read_res = workspace.read_text(ws["id"], "notes.docx")
    assert read_res["kind"] == "docx"
    assert "项目里程碑计划" in read_res["content"]


def test_hybrid_rag_fts5_and_vector_rrf_ranking():
    # 添加订阅会话
    db.ex("INSERT INTO channels(key,name,type) VALUES('feishu','飞书','im')")
    db.ex("INSERT INTO subscriptions(channel_key,account_key,conv_key,conv_title,active,added_at) "
          "VALUES('feishu','','conv_arch','架构评审群',1,?)", (db.now_iso(),))
    db.ex("INSERT INTO subscriptions(channel_key,account_key,conv_key,conv_title,active,added_at) "
          "VALUES('feishu','','conv_unsub','未订阅群',0,?)", (db.now_iso(),))

    ingest.ingest("feishu", "conv_arch", "架构评审群", "林总", "2026-12-01 10:00",
                  "下周三下午3点评审 FTS5 全文索引和向量混合检索引擎方案，请提前准备好压测数据。",
                  "m-arch-1", async_llm=False)
    ingest.ingest("feishu", "conv_arch", "架构评审群", "王五", "2026-12-01 10:05",
                  "哈哈哈哈中午吃啥", "m-arch-2", async_llm=False)
    ingest.ingest("feishu", "conv_unsub", "未订阅群", "路人", "2026-12-01 10:10",
                  "FTS5 混合检索方案在未订阅群里不应被召回", "m-unsub-1", async_llm=False)

    hits = rag.search_messages("向量混合检索压测方案", subscribed_only=True, exclude_chatter=True)
    assert len(hits) == 1
    assert hits[0]["dedup_key"] == "m-arch-1"
    assert hits[0]["match_mode"] == "hybrid"

    # Agent 工具端到端调用
    rendered = agent.t_search_messages({"query": "混合检索引擎"})
    assert "架构评审群" in rendered
    assert "未订阅群" not in rendered

    # 知识库文档混合检索 + 删除同步清理
    doc_id = db.insert(
        "INSERT INTO knowledge_docs(title,content,source,created_at) VALUES(?,?,?,?)",
        ("RAG 混合检索规范", "使用 SQLite FTS5 BM25 与余弦相似度向量召回，通过 RRF 融合排序。", "内部文档", db.now_iso()),
    )
    doc = db.q("SELECT * FROM knowledge_docs WHERE id=?", (doc_id,))[0]
    rag.index_knowledge_doc(doc, force=True)

    kb_res = workbench.search_knowledge("RRF 融合排序 向量召回")
    assert kb_res
    assert kb_res[0]["title"] == "RAG 混合检索规范"
    assert kb_res[0]["match_mode"] == "hybrid"

    rag.delete_source("knowledge_doc", doc_id)
    assert db.q("SELECT * FROM rag_chunks WHERE source_type='knowledge_doc' AND source_id=?", (str(doc_id),)) == []


def test_remote_embedding_provider_integration(monkeypatch):
    # 模拟配置远端 OpenAI 兼容 Embedding 接口
    db.set_setting("embedding_model", "text-embedding-3-small")
    db.set_setting("llm_base_url", "https://mock.local/v1")
    db.set_setting("llm_api_key", "sk-test")

    def fake_embed(texts, model=None, timeout=(8, 25)):
        vecs = []
        for t in texts:
            if "报销" in t or "发票" in t:
                vecs.append([0.9, 0.1, 0.0, 0.0])
            else:
                vecs.append([0.0, 0.1, 0.9, 0.0])
        return vecs

    monkeypatch.setattr(llm, "embed", fake_embed)

    rag.index_document("knowledge_doc", "remote-1", "财务制度", "差旅发票需在月底前提交审核。")
    rag.index_document("knowledge_doc", "remote-2", "研发规范", "代码合并前需要通过单元测试。")

    # 查询词“报销”在文档中无字面出现，但远端向量与“发票”高度一致，验证纯向量语义召回生效！
    hits = rag.hybrid_search("报销流程", source_types=["knowledge_doc"], limit=5)
    assert hits
    assert hits[0]["source_id"] == "remote-1"
    assert hits[0]["vector_score"] > 0.9
    stats = rag.stats()
    assert stats["embedding_mode"] == "remote"
    assert stats["embedding_model"] == "text-embedding-3-small"


def test_llm_async_structured_triage_and_hallucination_guard(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda model=None: True)

    def fake_complete_json(messages, model=None, temperature=0.1, max_tokens=800, timeout=(8, 35)):
        user_content = messages[-1]["content"]
        target_part = user_content.split("待分诊消息：", 1)[-1]
        if "周四下午4点" in target_part:
            return {
                "grp": "schedule",
                "confidence": 0.95,
                "reason": "明确约定周四下午产品终审会议",
                "priority": "high",
                "title": "产品终审会议",
                "schedule_time": "2026-12-03 16:00",
                "todo_text": None,
                "action_items": ["准备终审演示稿"],
            }
        # 测试防幻觉：原消息没有任何时间，但模型编造了一个 schedule_time
        return {
            "grp": "todo",
            "confidence": 0.91,
            "reason": "老板要求整理竞品分析报告",
            "priority": "high",
            "title": "整理竞品分析报告",
            "schedule_time": "2026-12-09 10:00",
            "todo_text": "整理最新竞品分析报告并同步给团队",
            "action_items": ["整理竞品分析报告"],
        }

    monkeypatch.setattr(llm, "complete_json", fake_complete_json)

    # 入站 1：原本规则可能识别为 schedule，异步 LLM 进一步结构化补全标题/理由/高置信度
    m1, _, _ = ingest.ingest(
        "feishu", "conv_prod", "产品研发群", "产品总监", "2026-12-01 09:30",
        "各位注意，周四下午4点开产品终审会，别迟到。", "async-1", async_llm=True,
    )
    # 入站 2：纯口语未命中规则关键词，但异步 LLM 精准识别为 todo，且拦截掉编造的 schedule_time
    m2, _, _ = ingest.ingest(
        "feishu", "conv_prod", "产品研发群", "CEO", "2026-12-01 09:35",
        "最近竞品动作很大，你抽空把竞品分析报告梳理一下同步团队。", "async-2", async_llm=True,
    )

    assert triage.wait_idle(timeout=5.0) is True

    row1 = db.q("SELECT * FROM messages WHERE id=?", (m1["id"],))[0]
    assert row1["grp"] == "schedule"
    assert row1["triage_status"] == "llm"
    assert row1["triage_confidence"] == pytest.approx(0.95)
    assert "产品终审" in row1["triage_reason"]
    evt = db.q("SELECT * FROM schedule_events WHERE source_msg_id=?", (m1["id"],))[0]
    assert evt["title"] == "产品终审会议"
    assert evt["start_at"] == "2026-12-03 16:00"

    row2 = db.q("SELECT * FROM messages WHERE id=?", (m2["id"],))[0]
    assert row2["grp"] == "todo"
    assert row2["triage_status"] == "llm"
    meta2 = json.loads(row2["triage_meta"])
    assert meta2["schedule_time"] is None  # 幻觉时间被成功拦截
    todo = db.q("SELECT * FROM todos WHERE source_msg_id=?", (m2["id"],))[0]
    assert "竞品分析报告" in todo["text"]
    assert todo["quadrant"] == "important_urgent"


def test_conversation_summary_rule_and_llm_with_cache(monkeypatch):
    ingest.ingest("feishu", "conv_sum", "核心项目群", "张三", "2026-12-01 11:00",
                  "明天上午10点项目启动会，请准时参加。", "sum-1", async_llm=False)
    ingest.ingest("feishu", "conv_sum", "核心项目群", "李四", "2026-12-01 11:05",
                  "收到，请王五下班前提交接口文档。", "sum-2", async_llm=False)

    # 1) 无 LLM 时走规则摘要并落库缓存
    monkeypatch.setattr(llm, "available", lambda model=None: False)
    s1 = triage.summarize_conversation("feishu", "conv_sum")
    assert s1["mode"] == "rule"
    assert s1["cached"] is False
    assert s1["message_count"] == 2
    assert "核心项目群" in s1["summary"]
    assert len(s1["action_items"]) >= 1

    # 二次调用命中缓存
    s2 = triage.summarize_conversation("feishu", "conv_sum")
    assert s2["cached"] is True
    assert s2["summary"] == s1["summary"]

    # 2) 开启 LLM 后强制刷新生成结构化 LLM 摘要
    monkeypatch.setattr(llm, "available", lambda model=None: True)
    monkeypatch.setattr(llm, "complete_json", lambda *args, **kwargs: {
        "summary": "核心项目群确认明天上午10点召开项目启动会，并明确由王五在下班前提交接口文档。",
        "key_points": ["明天上午10点召开项目启动会", "王五负责提交接口文档"],
        "action_items": ["王五下班前提交接口文档", "全员参加明天10点启动会"],
        "decisions": ["启动会时间定在明天上午10点"],
        "participants": ["张三", "李四"],
    })
    s3 = triage.summarize_conversation("feishu", "conv_sum", force=True)
    assert s3["mode"] == "llm"
    assert s3["cached"] is False
    assert "项目启动会" in s3["summary"]
    assert "王五下班前提交接口文档" in s3["action_items"]
    assert "启动会时间定在明天上午10点" in s3["decisions"]
