import re
from dataclasses import dataclass
from pathlib import Path

MAX_PDF_PAGES = 300


@dataclass(frozen=True)
class ParsedSection:
    title: str
    content: str
    page_from: int | None
    page_to: int | None


@dataclass(frozen=True)
class ParsedDocument:
    sections: list[ParsedSection]
    page_count: int | None


class DocumentParseError(Exception):
    """可直接展示给用户的解析失败原因。"""


def parse_document(path: Path, doc_type: str) -> ParsedDocument:
    suffix = doc_type.lower()
    if suffix == "md":
        return _parse_markdown(path)
    if suffix == "docx":
        return _parse_docx(path)
    if suffix == "pdf":
        return _parse_pdf(path)
    raise DocumentParseError("不支持的文件类型")


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        try:
            return path.read_text(encoding="gb18030")
        except UnicodeDecodeError as exc:
            raise DocumentParseError("文件编码无法识别，请转换为 UTF-8 后重试") from exc


def _parse_markdown(path: Path) -> ParsedDocument:
    text = _read_text(path).replace("\r\n", "\n")
    heading = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
    sections: list[tuple[str, list[str]]] = []
    preamble: list[str] = []
    current_title: str | None = None
    current_lines: list[str] = []
    for line in text.split("\n"):
        match = heading.match(line)
        if match:
            if current_title is not None:
                sections.append((current_title, current_lines))
            elif any(item.strip() for item in current_lines):
                preamble.append("\n".join(current_lines))
            current_title = match.group(2).strip()
            current_lines = []
            continue
        if current_title is None:
            current_lines.append(line)
        else:
            current_lines.append(line)
    if current_title is not None:
        sections.append((current_title, current_lines))
    elif current_lines:
        preamble.extend(current_lines)

    parsed: list[ParsedSection] = []
    preamble_text = "\n".join(preamble).strip()
    if preamble_text:
        parsed.append(ParsedSection("正文", preamble_text, None, None))
    for title, lines in sections:
        content = "\n".join(lines).strip()
        if content or title:
            parsed.append(ParsedSection(title or "未命名章节", content, None, None))
    if not parsed:
        parsed.append(ParsedSection("正文", text.strip() or "（空文档）", None, None))
    return ParsedDocument(parsed, None)


def _parse_docx(path: Path) -> ParsedDocument:
    try:
        from docx import Document as DocxDocument
    except ImportError as exc:  # pragma: no cover - 仅缺少可选依赖时触发
        raise DocumentParseError("DOCX 解析组件不可用，请联系管理员") from exc

    try:
        document = DocxDocument(str(path))
    except Exception as exc:
        raise DocumentParseError("DOCX 文件无法打开，请检查文件是否损坏") from exc

    sections: list[tuple[str, list[str]]] = []
    preamble: list[str] = []
    current_title: str | None = None
    current_lines: list[str] = []

    def is_heading(paragraph) -> bool:
        style = (paragraph.style.name or "").lower()
        return style.startswith("heading") or style.startswith("标题")

    def flush() -> None:
        nonlocal current_title, current_lines
        if current_title is not None:
            sections.append((current_title, current_lines))
            current_title = None
            current_lines = []

    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        if is_heading(paragraph):
            flush()
            current_title = text[:255]
        elif current_title is None:
            preamble.append(text)
        else:
            current_lines.append(text)
    flush()

    parsed: list[ParsedSection] = []
    preamble_text = "\n".join(preamble).strip()
    if preamble_text:
        parsed.append(ParsedSection("正文", preamble_text, None, None))
    for title, lines in sections:
        parsed.append(ParsedSection(title or "未命名章节", "\n".join(lines).strip(), None, None))
    if not parsed:
        parsed.append(ParsedSection("正文", "（空文档）", None, None))
    return ParsedDocument(parsed, None)


def _parse_pdf(path: Path) -> ParsedDocument:
    try:
        import fitz
    except ImportError as exc:  # pragma: no cover - 仅缺少可选依赖时触发
        raise DocumentParseError("PDF 解析组件不可用，请联系管理员") from exc

    try:
        document = fitz.open(str(path))
    except Exception as exc:
        raise DocumentParseError("PDF 文件无法打开，请检查文件是否损坏") from exc

    try:
        if document.page_count > MAX_PDF_PAGES:
            raise DocumentParseError("PDF 页数超过 300 页限制")
        sections: list[ParsedSection] = []
        for index in range(document.page_count):
            text = document.load_page(index).get_text("text").strip()
            if not text:
                continue
            first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
            title = first_line[:60] or f"第 {index + 1} 页"
            sections.append(
                ParsedSection(
                    title=title,
                    content=text,
                    page_from=index + 1,
                    page_to=index + 1,
                )
            )
        if not sections:
            raise DocumentParseError("PDF 没有可提取的文本内容，请确认文件不是扫描件")
        return ParsedDocument(sections, document.page_count)
    finally:
        document.close()
