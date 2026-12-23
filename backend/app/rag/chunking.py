"""章节感知的文档切片：按段落/句子聚合，带重叠窗口与内容哈希。"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Protocol

_SENTENCE_BOUNDARY = re.compile(r"(?<=[。！？；!?;\n])")
_WHITESPACE = re.compile(r"[ \t]+")


@dataclass(frozen=True)
class ChunkDraft:
    section_index: int
    chunk_index: int
    content: str
    content_hash: str


class SectionLike(Protocol):
    content: str


def _normalize(text: str) -> str:
    return _WHITESPACE.sub(" ", text.replace("\r\n", "\n")).strip()


def _split_long_paragraph(paragraph: str, size: int) -> list[str]:
    """把超长段落按句子边界切分；单句仍超长时硬切。"""
    pieces: list[str] = []
    for sentence in _SENTENCE_BOUNDARY.split(paragraph):
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(sentence) <= size:
            pieces.append(sentence)
            continue
        pieces.extend(sentence[index : index + size] for index in range(0, len(sentence), size))
    return pieces


def _units_for_section(content: str, size: int) -> list[str]:
    units: list[str] = []
    for paragraph in content.split("\n"):
        normalized = _normalize(paragraph)
        if not normalized:
            continue
        if len(normalized) <= size:
            units.append(normalized)
        else:
            units.extend(_split_long_paragraph(normalized, size))
    return units


def _pack_units(units: list[str], size: int, overlap: int) -> list[str]:
    chunks: list[str] = []
    current = ""
    for unit in units:
        if not current:
            current = unit
            continue
        candidate = f"{current}\n{unit}"
        if len(candidate) <= size:
            current = candidate
            continue
        chunks.append(current)
        tail = current[-overlap:] if overlap > 0 else ""
        if tail and len(tail) + 1 + len(unit) > size:
            allowed = max(0, size - len(unit) - 1)
            tail = tail[-allowed:] if allowed > 0 else ""
        current = f"{tail}\n{unit}".strip() if tail else unit
    if current:
        chunks.append(current)
    return chunks


def chunk_sections(
    sections: list[SectionLike],
    *,
    chunk_size: int = 600,
    overlap: int = 80,
) -> list[ChunkDraft]:
    """将文档章节切分为可检索切片，chunk_index 在文档内全局递增。"""
    size = max(100, chunk_size)
    safe_overlap = max(0, min(overlap, size // 2))
    drafts: list[ChunkDraft] = []
    for section_index, section in enumerate(sections):
        content = _normalize(section.content)
        if not content:
            continue
        units = _units_for_section(content, size)
        for piece in _pack_units(units, size, safe_overlap):
            piece = _normalize(piece)
            if not piece:
                continue
            drafts.append(
                ChunkDraft(
                    section_index=section_index,
                    chunk_index=len(drafts),
                    content=piece,
                    content_hash=hashlib.sha256(piece.encode("utf-8")).hexdigest(),
                )
            )
    return drafts
