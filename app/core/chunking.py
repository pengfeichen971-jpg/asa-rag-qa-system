from __future__ import annotations

from .config import CONFIG
from .models import Chunk, ParsedBlock, ParsedDocument
from .utils import normalize_text, stable_hash


def chunk_document(doc: ParsedDocument, strategy: str) -> list[Chunk]:
    strategy = strategy.lower()
    if strategy == "fixed":
        chunks = _fixed_chunks(doc)
    elif strategy == "recursive":
        chunks = _recursive_chunks(doc)
    elif strategy == "ste":
        chunks = _ste_chunks(doc)
    else:
        raise ValueError(f"Unsupported chunk strategy: {strategy}")
    for prev, current, nxt in zip([None] + chunks[:-1], chunks, chunks[1:] + [None]):
        current.prev_chunk_id = prev.chunk_id if prev else None
        current.next_chunk_id = nxt.chunk_id if nxt else None
    return chunks


def _make_chunk(doc: ParsedDocument, strategy: str, index: int, text: str, section_path: str, source_locator: str, block_types: list[str] | None = None) -> Chunk:
    text = normalize_text(text)
    content_hash = stable_hash(text, length=16)
    chunk_id = stable_hash(doc.doc_id, strategy, CONFIG.config_hash, index, content_hash, length=24)
    embedding_text = f"{doc.title}\n{section_path}\n{text}"
    return Chunk(
        chunk_id=chunk_id,
        doc_id=doc.doc_id,
        doc_title=doc.title,
        file_name=doc.file_name,
        strategy=strategy,
        chunk_index=index,
        text=text,
        embedding_text=embedding_text,
        section_path=section_path,
        source_locator=source_locator,
        prev_chunk_id=None,
        next_chunk_id=None,
        content_hash=content_hash,
        config_hash=CONFIG.config_hash,
        metadata={**doc.metadata, "block_types": ",".join(block_types or [])},
    )


def _sliding_text(parts: list[ParsedBlock], max_chars: int, overlap: int) -> list[tuple[str, str, str, list[str]]]:
    text = "\n".join(block.text for block in parts)
    locators = [block.source_locator for block in parts]
    section_path = parts[0].section_path if parts else ""
    block_types = sorted({block.block_type for block in parts})
    result = []
    start = 0
    while start < len(text):
        end = min(len(text), start + max_chars)
        piece = normalize_text(text[start:end])
        if piece:
            result.append((piece, section_path, f"{locators[0]}..{locators[-1]}", block_types))
        if end >= len(text):
            break
        start = max(0, end - overlap)
    return result


def _fixed_chunks(doc: ParsedDocument) -> list[Chunk]:
    pieces = _sliding_text(doc.blocks, CONFIG.fixed_chunk_chars, CONFIG.fixed_overlap_chars)
    return [_make_chunk(doc, "fixed", idx, text, section, locator, block_types) for idx, (text, section, locator, block_types) in enumerate(pieces)]


def _recursive_chunks(doc: ParsedDocument) -> list[Chunk]:
    groups: list[list[ParsedBlock]] = []
    current: list[ParsedBlock] = []
    current_len = 0
    for block in doc.blocks:
        block_len = len(block.text)
        if current and current_len + block_len > CONFIG.recursive_chunk_chars:
            groups.append(current)
            overlap_blocks = current[-1:] if current else []
            current = overlap_blocks[:]
            current_len = sum(len(item.text) for item in current)
        current.append(block)
        current_len += block_len
    if current:
        groups.append(current)
    pieces = []
    for group in groups:
        if sum(len(block.text) for block in group) > CONFIG.recursive_chunk_chars * 1.25:
            pieces.extend(_sliding_text(group, CONFIG.recursive_chunk_chars, CONFIG.recursive_overlap_chars))
        else:
            pieces.append(("\n".join(block.text for block in group), group[0].section_path, f"{group[0].source_locator}..{group[-1].source_locator}", sorted({block.block_type for block in group})))
    return [_make_chunk(doc, "recursive", idx, text, section, locator, block_types) for idx, (text, section, locator, block_types) in enumerate(pieces)]


def _ste_chunks(doc: ParsedDocument) -> list[Chunk]:
    groups: list[list[ParsedBlock]] = []
    current: list[ParsedBlock] = []
    current_section = ""
    current_len = 0
    for block in doc.blocks:
        same_section = block.section_path == current_section or not current
        if current and (not same_section or current_len + len(block.text) > CONFIG.ste_chunk_chars):
            groups.append(current)
            if same_section:
                current = current[-1:] if current else []
                current_len = sum(len(item.text) for item in current)
            else:
                current = []
                current_len = 0
        current.append(block)
        current_section = block.section_path
        current_len += len(block.text)
    if current:
        groups.append(current)
    pieces = []
    for group in groups:
        section = group[0].section_path
        context_prefix = f"章节路径：{section}\n来源文档：{doc.title}\n"
        text = context_prefix + "\n".join(block.text for block in group)
        if len(text) > CONFIG.ste_chunk_chars * 1.35:
            temp_block = ParsedBlock(text=text, section_path=section, source_locator=group[0].source_locator, block_type="ste_split")
            pieces.extend(_sliding_text([temp_block], CONFIG.ste_chunk_chars, CONFIG.ste_overlap_chars))
        else:
            pieces.append((text, section, f"{group[0].source_locator}..{group[-1].source_locator}", sorted({block.block_type for block in group})))
    return [_make_chunk(doc, "ste", idx, text, section, locator, block_types) for idx, (text, section, locator, block_types) in enumerate(pieces)]
