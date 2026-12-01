# -*- coding: utf-8 -*-
"""统一文档与附件解析引擎：支持纯文本、PDF、Word (.docx) 与 Excel (.xlsx/.xlsm)。"""
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

TEXT_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".ts", ".tsx", ".vue", ".json", ".csv",
    ".yaml", ".yml", ".toml", ".xml", ".html", ".htm", ".css", ".log",
    ".ini", ".cfg", ".java", ".go", ".rs", ".sql",
}
DOCUMENT_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".xlsm"}
SUPPORTED_EXTENSIONS = TEXT_EXTENSIONS | DOCUMENT_EXTENSIONS

MAX_TEXT_BYTES = 2 * 1024 * 1024
MAX_DOCUMENT_BYTES = 20 * 1024 * 1024
MAX_PDF_PAGES = 120
MAX_EXCEL_SHEETS = 30
MAX_EXCEL_ROWS = 500
MAX_EXCEL_COLS = 50


def suffix_of(path_or_name):
    return Path(str(path_or_name or "")).suffix.lower()


def is_document(path_or_name):
    return suffix_of(path_or_name) in DOCUMENT_EXTENSIONS


def is_supported(path_or_name):
    return suffix_of(path_or_name) in SUPPORTED_EXTENSIONS


def _clean_cell(value):
    text = str(value if value is not None else "").replace("\r\n", " ").replace("\n", " ").replace("|", "\\|")
    return re.sub(r"\s+", " ", text).strip()


def _format_markdown_table(rows):
    cleaned = [[_clean_cell(cell) for cell in row] for row in rows if any(_clean_cell(cell) for cell in row)]
    if not cleaned:
        return ""
    width = max(len(row) for row in cleaned)
    normalized = [row + [""] * (width - len(row)) for row in cleaned]
    header = normalized[0]
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * width) + " |",
    ]
    for row in normalized[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _extract_pdf(path, max_chars):
    pages_text = []
    total_pages = 0
    used_chars = 0
    truncated = False

    try:
        import fitz  # PyMuPDF

        with fitz.open(str(path)) as doc:
            if doc.is_encrypted:
                return {"ok": False, "kind": "pdf", "text": "", "meta": {}, "truncated": False,
                        "error": "PDF 已加密，无法解析文本内容"}
            total_pages = len(doc)
            for idx in range(min(total_pages, MAX_PDF_PAGES)):
                page_text = (doc[idx].get_text("text") or "").strip()
                if not page_text:
                    continue
                block = f"--- 第 {idx + 1} 页 ---\n{page_text}"
                if used_chars + len(block) > max_chars:
                    remaining = max(0, max_chars - used_chars)
                    if remaining > 0:
                        pages_text.append(block[:remaining])
                    truncated = True
                    break
                pages_text.append(block)
                used_chars += len(block) + 2
            if total_pages > MAX_PDF_PAGES:
                truncated = True
    except ImportError:
        try:
            from pypdf import PdfReader
        except ImportError:
            try:
                from PyPDF2 import PdfReader
            except ImportError:
                return {"ok": False, "kind": "pdf", "text": "", "meta": {}, "truncated": False,
                        "error": "未安装 PDF 解析库（PyMuPDF 或 pypdf）"}
        reader = PdfReader(str(path))
        if getattr(reader, "is_encrypted", False):
            return {"ok": False, "kind": "pdf", "text": "", "meta": {}, "truncated": False,
                    "error": "PDF 已加密，无法解析文本内容"}
        total_pages = len(reader.pages)
        for idx in range(min(total_pages, MAX_PDF_PAGES)):
            page_text = (reader.pages[idx].extract_text() or "").strip()
            if not page_text:
                continue
            block = f"--- 第 {idx + 1} 页 ---\n{page_text}"
            if used_chars + len(block) > max_chars:
                remaining = max(0, max_chars - used_chars)
                if remaining > 0:
                    pages_text.append(block[:remaining])
                truncated = True
                break
            pages_text.append(block)
            used_chars += len(block) + 2
        if total_pages > MAX_PDF_PAGES:
            truncated = True
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "kind": "pdf", "text": "", "meta": {}, "truncated": False,
                "error": f"PDF 解析失败：{exc}"}

    text = "\n\n".join(pages_text).strip()
    if not text:
        return {
            "ok": True,
            "kind": "pdf",
            "text": f"（PDF 共 {total_pages} 页，未检测到可提取的文本层，可能是纯图片扫描件）",
            "meta": {"pages": total_pages, "scanned": True},
            "truncated": False,
        }
    return {
        "ok": True,
        "kind": "pdf",
        "text": text,
        "meta": {"pages": total_pages},
        "truncated": truncated,
    }


def _extract_docx_xml_fallback(path, max_chars):
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    blocks = []
    used = 0
    truncated = False
    with zipfile.ZipFile(str(path), "r") as zf:
        if "word/document.xml" not in zf.namelist():
            return {"ok": False, "kind": "docx", "text": "", "meta": {}, "truncated": False,
                    "error": "无效的 Word (.docx) 文件结构"}
        root = ET.fromstring(zf.read("word/document.xml"))
        body = root.find("w:body", ns)
        if body is None:
            body = root
        for child in body:
            tag = child.tag.rsplit("}", 1)[-1]
            block = ""
            if tag == "p":
                texts = [t.text for t in child.findall(".//w:t", ns) if t.text]
                block = "".join(texts).strip()
            elif tag == "tbl":
                rows = []
                for tr in child.findall("w:tr", ns):
                    row = []
                    for tc in tr.findall("w:tc", ns):
                        cell_texts = [t.text for t in tc.findall(".//w:t", ns) if t.text]
                        row.append("".join(cell_texts).strip())
                    if row:
                        rows.append(row)
                block = _format_markdown_table(rows)
            if not block:
                continue
            if used + len(block) > max_chars:
                remaining = max(0, max_chars - used)
                if remaining > 0:
                    blocks.append(block[:remaining])
                truncated = True
                break
            blocks.append(block)
            used += len(block) + 2
    return {
        "ok": True,
        "kind": "docx",
        "text": "\n\n".join(blocks).strip(),
        "meta": {"blocks": len(blocks), "engine": "xml"},
        "truncated": truncated,
    }


def _extract_docx(path, max_chars):
    try:
        from docx import Document
        from docx.oxml.table import CT_Tbl
        from docx.oxml.text.paragraph import CT_P
        from docx.table import Table
        from docx.text.paragraph import Paragraph

        doc = Document(str(path))
        blocks = []
        used = 0
        truncated = False
        for child in doc.element.body.iterchildren():
            block = ""
            if isinstance(child, CT_P):
                para = Paragraph(child, doc)
                text = (para.text or "").strip()
                if text:
                    style_name = (getattr(para.style, "name", "") or "").lower()
                    if style_name.startswith("heading"):
                        m = re.search(r"(\d+)", style_name)
                        level = min(6, max(1, int(m.group(1)))) if m else 2
                        block = f"{'#' * level} {text}"
                    else:
                        block = text
            elif isinstance(child, CT_Tbl):
                table = Table(child, doc)
                rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
                block = _format_markdown_table(rows)
            if not block:
                continue
            if used + len(block) > max_chars:
                remaining = max(0, max_chars - used)
                if remaining > 0:
                    blocks.append(block[:remaining])
                truncated = True
                break
            blocks.append(block)
            used += len(block) + 2
        return {
            "ok": True,
            "kind": "docx",
            "text": "\n\n".join(blocks).strip(),
            "meta": {"blocks": len(blocks), "engine": "python-docx"},
            "truncated": truncated,
        }
    except ImportError:
        try:
            return _extract_docx_xml_fallback(path, max_chars)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "kind": "docx", "text": "", "meta": {}, "truncated": False,
                    "error": f"Word 解析失败：{exc}"}
    except Exception as exc:  # noqa: BLE001
        try:
            return _extract_docx_xml_fallback(path, max_chars)
        except Exception:  # noqa: BLE001
            return {"ok": False, "kind": "docx", "text": "", "meta": {}, "truncated": False,
                    "error": f"Word 解析失败：{exc}"}


def _col_ref_to_index(ref):
    letters = "".join(ch for ch in str(ref or "") if ch.isalpha()).upper()
    index = 0
    for ch in letters:
        index = index * 26 + (ord(ch) - ord("A") + 1)
    return max(0, index - 1)


def _extract_xlsx_xml_fallback(path, max_chars):
    sections = []
    used = 0
    truncated = False
    sheet_count = 0

    with zipfile.ZipFile(str(path), "r") as zf:
        names = set(zf.namelist())
        shared_strings = []
        if "xl/sharedStrings.xml" in names:
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root:
                if si.tag.rsplit("}", 1)[-1] != "si":
                    continue
                parts = [elem.text for elem in si.iter() if elem.tag.rsplit("}", 1)[-1] == "t" and elem.text]
                shared_strings.append("".join(parts))

        rels_map = {}
        if "xl/_rels/workbook.xml.rels" in names:
            rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            for rel in rels_root:
                rid = rel.attrib.get("Id")
                target = rel.attrib.get("Target", "")
                if rid and target:
                    if not target.startswith("xl/"):
                        target = "xl/" + target.lstrip("/")
                    rels_map[rid] = target

        sheets = []
        if "xl/workbook.xml" in names:
            wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
            for elem in wb_root.iter():
                if elem.tag.rsplit("}", 1)[-1] == "sheet":
                    title = elem.attrib.get("name") or f"Sheet{len(sheets) + 1}"
                    rid = next((v for k, v in elem.attrib.items() if k.endswith("}id") or k == "r:id"), "")
                    target = rels_map.get(rid, "")
                    if target and target in names:
                        sheets.append((title, target))
        if not sheets:
            sheet_files = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
            sheets = [(Path(n).stem, n) for n in sheet_files]

        sheet_count = len(sheets)
        for title, target in sheets[:MAX_EXCEL_SHEETS]:
            sheet_root = ET.fromstring(zf.read(target))
            rows = []
            for row_elem in sheet_root.iter():
                if row_elem.tag.rsplit("}", 1)[-1] != "row":
                    continue
                if len(rows) >= MAX_EXCEL_ROWS:
                    truncated = True
                    break
                row_values = {}
                max_col = -1
                for cell in row_elem:
                    if cell.tag.rsplit("}", 1)[-1] != "c":
                        continue
                    ref = cell.attrib.get("r", "")
                    col_idx = _col_ref_to_index(ref) if ref else (max_col + 1)
                    if col_idx >= MAX_EXCEL_COLS:
                        continue
                    cell_type = cell.attrib.get("t", "")
                    value = ""
                    if cell_type == "inlineStr":
                        parts = [e.text for e in cell.iter() if e.tag.rsplit("}", 1)[-1] == "t" and e.text]
                        value = "".join(parts)
                    else:
                        v_elem = next((e for e in cell if e.tag.rsplit("}", 1)[-1] == "v"), None)
                        raw = v_elem.text if v_elem is not None and v_elem.text is not None else ""
                        if cell_type == "s":
                            try:
                                value = shared_strings[int(raw)]
                            except (ValueError, IndexError):
                                value = raw
                        elif cell_type == "b":
                            value = "TRUE" if raw == "1" else "FALSE"
                        else:
                            value = raw
                    if value != "":
                        row_values[col_idx] = value
                        if col_idx > max_col:
                            max_col = col_idx
                if max_col >= 0:
                    rows.append([row_values.get(i, "") for i in range(max_col + 1)])
            table_md = _format_markdown_table(rows)
            if not table_md:
                continue
            section = f"## 工作表：{title}\n{table_md}"
            if used + len(section) > max_chars:
                remaining = max(0, max_chars - used)
                if remaining > 0:
                    sections.append(section[:remaining])
                truncated = True
                break
            sections.append(section)
            used += len(section) + 2
        if sheet_count > MAX_EXCEL_SHEETS:
            truncated = True

    return {
        "ok": True,
        "kind": "xlsx",
        "text": "\n\n".join(sections).strip(),
        "meta": {"sheets": sheet_count, "engine": "xml"},
        "truncated": truncated,
    }


def _extract_xlsx(path, max_chars):
    try:
        import openpyxl

        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        try:
            sections = []
            used = 0
            truncated = False
            sheet_names = wb.sheetnames
            for name in sheet_names[:MAX_EXCEL_SHEETS]:
                ws = wb[name]
                rows = []
                for idx, row in enumerate(ws.iter_rows(values_only=True)):
                    if idx >= MAX_EXCEL_ROWS:
                        truncated = True
                        break
                    sliced = list(row[:MAX_EXCEL_COLS])
                    if any(cell is not None and str(cell).strip() for cell in sliced):
                        rows.append(sliced)
                table_md = _format_markdown_table(rows)
                if not table_md:
                    continue
                section = f"## 工作表：{name}\n{table_md}"
                if used + len(section) > max_chars:
                    remaining = max(0, max_chars - used)
                    if remaining > 0:
                        sections.append(section[:remaining])
                    truncated = True
                    break
                sections.append(section)
                used += len(section) + 2
            if len(sheet_names) > MAX_EXCEL_SHEETS:
                truncated = True
            return {
                "ok": True,
                "kind": "xlsx",
                "text": "\n\n".join(sections).strip(),
                "meta": {"sheets": len(sheet_names), "engine": "openpyxl"},
                "truncated": truncated,
            }
        finally:
            wb.close()
    except ImportError:
        try:
            return _extract_xlsx_xml_fallback(path, max_chars)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "kind": "xlsx", "text": "", "meta": {}, "truncated": False,
                    "error": f"Excel 解析失败：{exc}"}
    except Exception as exc:  # noqa: BLE001
        try:
            return _extract_xlsx_xml_fallback(path, max_chars)
        except Exception:  # noqa: BLE001
            return {"ok": False, "kind": "xlsx", "text": "", "meta": {}, "truncated": False,
                    "error": f"Excel 解析失败：{exc}"}


def extract_text(path, max_chars=200000):
    """从本地文件提取文本内容，支持纯文本/代码、PDF、DOCX、XLSX/XLSM。"""
    target = Path(path)
    if not target.exists() or not target.is_file():
        return {"ok": False, "kind": "unknown", "text": "", "meta": {}, "truncated": False,
                "error": "文件不存在"}
    ext = target.suffix.lower()
    size = target.stat().st_size
    if ext == ".doc":
        return {"ok": False, "kind": "doc", "text": "", "meta": {}, "truncated": False,
                "error": "暂不支持旧版 .doc 二进制格式，请另存为 .docx 后重试"}
    if ext == ".xls":
        return {"ok": False, "kind": "xls", "text": "", "meta": {}, "truncated": False,
                "error": "暂不支持旧版 .xls 二进制格式，请另存为 .xlsx 后重试"}

    if ext in DOCUMENT_EXTENSIONS:
        if size > MAX_DOCUMENT_BYTES:
            return {"ok": False, "kind": ext.lstrip("."), "text": "", "meta": {}, "truncated": False,
                    "error": f"文档超过 {MAX_DOCUMENT_BYTES // (1024 * 1024)}MB 限制"}
        if ext == ".pdf":
            return _extract_pdf(target, max_chars)
        if ext == ".docx":
            return _extract_docx(target, max_chars)
        if ext in (".xlsx", ".xlsm"):
            return _extract_xlsx(target, max_chars)

    if ext in TEXT_EXTENSIONS:
        if size > MAX_TEXT_BYTES:
            return {"ok": False, "kind": "text", "text": "", "meta": {}, "truncated": False,
                    "error": f"文本文件超过 {MAX_TEXT_BYTES // (1024 * 1024)}MB 限制"}
        try:
            content = target.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as exc:
            return {"ok": False, "kind": "text", "text": "", "meta": {}, "truncated": False,
                    "error": f"文件读取失败：{exc}"}
        truncated = len(content) > max_chars
        return {
            "ok": True,
            "kind": "text",
            "text": content[:max_chars],
            "meta": {"size": size},
            "truncated": truncated,
        }

    return {"ok": False, "kind": "binary", "text": "", "meta": {}, "truncated": False,
            "error": f"暂不支持 {ext or '未知'} 格式的文本提取（支持文本/代码、PDF、Word .docx、Excel .xlsx）"}
