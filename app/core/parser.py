from __future__ import annotations

import csv
import re
from pathlib import Path
from xml.etree import ElementTree

import pdfplumber
from docx import Document
from openpyxl import load_workbook

from .models import ParsedBlock, ParsedDocument
from .utils import normalize_text


SUPPORTED_EXTENSIONS = {".docx", ".pdf", ".txt", ".md", ".html", ".xlsx", ".csv"}


def load_manifest(raw_dir: Path) -> dict[str, dict]:
    manifest = raw_dir / "05_Metadata_and_Testing" / "YK_RAG_Document_Manifest.xlsx"
    if not manifest.exists():
        return {}
    workbook = load_workbook(manifest, data_only=True)
    sheet = workbook["Documents"]
    rows = list(sheet.iter_rows(values_only=True))
    headers = [str(value) for value in rows[0]]
    result = {}
    for row in rows[1:]:
        item = {headers[i]: row[i] for i in range(len(headers))}
        if item.get("file_name"):
            result[str(item["file_name"])] = item
    return result


def discover_documents(raw_dir: Path) -> list[Path]:
    files = []
    for path in raw_dir.rglob("*"):
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
            if "QA_Benchmark" in path.name or "Conflict_Abstention" in path.name:
                continue
            if path.name.startswith("~$"):
                continue
            files.append(path)
    return sorted(files)


def parse_file(path: Path, manifest: dict[str, dict]) -> ParsedDocument:
    meta = manifest.get(path.name, {})
    doc_id = str(meta.get("doc_id") or path.stem)
    title = str(meta.get("title") or path.stem)
    roles = [part.strip() for part in str(meta.get("roles") or "").split(";") if part.strip()]
    parsed = ParsedDocument(
        doc_id=doc_id,
        title=title,
        file_name=path.name,
        path=str(path),
        category=str(meta.get("category") or path.parent.name),
        version=str(meta.get("version") or "V1.0"),
        access_level=str(meta.get("access_level") or "L1"),
        roles=roles,
        ingest_mode=str(meta.get("ingest_mode") or "CONTENT"),
        source_type=str(meta.get("category") or "DOCUMENT"),
        metadata={k: str(v) for k, v in meta.items() if v is not None},
    )
    suffix = path.suffix.lower()
    if suffix == ".docx":
        parsed.blocks = _parse_docx(path, title)
    elif suffix == ".pdf":
        parsed.blocks = _parse_pdf(path, title)
    elif suffix in {".md", ".txt"}:
        parsed.blocks = _parse_text(path, title)
    elif suffix == ".html":
        parsed.blocks = _parse_html(path, title)
    elif suffix == ".xlsx":
        parsed.blocks = _parse_xlsx(path, title)
    elif suffix == ".csv":
        parsed.blocks = _parse_csv(path, title)
    return parsed


def _parse_docx(path: Path, title: str) -> list[ParsedBlock]:
    doc = Document(path)
    blocks: list[ParsedBlock] = []
    heading_stack: list[str] = [title]
    order = 0
    for para in doc.paragraphs:
        text = normalize_text(para.text)
        if not text:
            continue
        style = para.style.name if para.style else ""
        if style.startswith("Heading") or re.match(r"^\d+(\.\d+)*\s+", text):
            level_match = re.search(r"(\d+)$", style)
            level = int(level_match.group(1)) if level_match else 2
            heading_stack = heading_stack[: max(1, level - 1)] + [text]
            block_type = "heading"
        else:
            block_type = "paragraph"
        order += 1
        blocks.append(ParsedBlock(text=text, section_path="/".join(heading_stack), source_locator=f"DOCX:p{order}", block_type=block_type, order=order))
    for table_index, table in enumerate(doc.tables, 1):
        for row_index, row in enumerate(table.rows, 1):
            cells = [normalize_text(cell.text) for cell in row.cells if normalize_text(cell.text)]
            if cells:
                order += 1
                blocks.append(ParsedBlock(text=" | ".join(cells), section_path="/".join(heading_stack), source_locator=f"DOCX:table{table_index}:row{row_index}", block_type="table_row", order=order))
    return blocks


def _parse_pdf(path: Path, title: str) -> list[ParsedBlock]:
    blocks: list[ParsedBlock] = []
    with pdfplumber.open(path) as pdf:
        for page_index, page in enumerate(pdf.pages, 1):
            text = normalize_text(page.extract_text() or "")
            if not text:
                continue
            for para_index, paragraph in enumerate(re.split(r"(?<=[。；.!?])\s+", text), 1):
                paragraph = normalize_text(paragraph)
                if paragraph:
                    blocks.append(ParsedBlock(text=paragraph, section_path=title, source_locator=f"PDF:p{page_index}:para{para_index}", block_type="paragraph", order=len(blocks) + 1))
    return blocks


def _parse_text(path: Path, title: str) -> list[ParsedBlock]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    blocks = []
    section = title
    for idx, line in enumerate(text.splitlines(), 1):
        line = normalize_text(line.strip("# ").strip())
        if not line:
            continue
        if path.suffix.lower() == ".md" and re.match(r"^#+\s+", line):
            section = f"{title}/{line.strip('# ')}"
        blocks.append(ParsedBlock(text=line, section_path=section, source_locator=f"LINE:{idx}", block_type="paragraph", order=idx))
    return blocks


def _parse_html(path: Path, title: str) -> list[ParsedBlock]:
    html = path.read_text(encoding="utf-8", errors="ignore")
    html = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html)
    html = re.sub(r"(?i)</(p|div|li|tr|h[1-6])>", "\n", html)
    text = re.sub(r"(?s)<.*?>", " ", html)
    blocks = []
    for idx, line in enumerate(text.splitlines(), 1):
        line = normalize_text(line)
        if line:
            blocks.append(ParsedBlock(text=line, section_path=title, source_locator=f"HTML:line{idx}", block_type="paragraph", order=idx))
    return blocks


def _parse_xlsx(path: Path, title: str) -> list[ParsedBlock]:
    workbook = load_workbook(path, data_only=True, read_only=True)
    blocks = []
    for ws in workbook.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        headers = [normalize_text(str(v)) if v is not None else "" for v in rows[0]]
        for row_index, row in enumerate(rows[1:], 2):
            parts = []
            for i, value in enumerate(row):
                if value is not None:
                    label = headers[i] if i < len(headers) and headers[i] else f"列{i+1}"
                    parts.append(f"{label}: {normalize_text(str(value))}")
            if parts:
                blocks.append(ParsedBlock(text="；".join(parts), section_path=f"{title}/{ws.title}", source_locator=f"XLSX:{ws.title}:row{row_index}", block_type="table_row", order=len(blocks) + 1))
    return blocks


def _parse_csv(path: Path, title: str) -> list[ParsedBlock]:
    blocks = []
    with path.open("r", encoding="utf-8", errors="ignore", newline="") as handle:
        rows = list(csv.reader(handle))
    headers = rows[0] if rows else []
    for row_index, row in enumerate(rows[1:], 2):
        parts = [f"{headers[i] if i < len(headers) else i}: {value}" for i, value in enumerate(row) if value]
        if parts:
            blocks.append(ParsedBlock(text="；".join(parts), section_path=title, source_locator=f"CSV:row{row_index}", block_type="table_row", order=len(blocks) + 1))
    return blocks
