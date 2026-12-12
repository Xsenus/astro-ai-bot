"""Вывод длинных отчётов в личном чате."""

import re
from html import escape


def mini_report_parts(content: str) -> list[str]:
    """Делит текст по абзацам до разметки HTML, сохраняя длинные строки и заголовки."""
    limit = 1600
    parts: list[str] = []
    lines: list[str] = []
    size = encoded = 0
    for raw in content.strip().splitlines():
        line = raw.strip()
        title = bool(re.match(r"^#{1,6}\s+", line))
        if title:
            line = line.lstrip("#").strip()
            if line == "Мягкий CTA купить полный отчёт":
                line = "Если хочется продолжить"
        else:
            line = re.sub(r"^Мягкий дисклеймер:\s*", "Об отчёте. ", line, flags=re.IGNORECASE)
        if not line:
            if lines and lines[-1]:
                lines.append("")
                size += 1
                encoded += 1
            continue
        while line:
            end = min(limit, len(line))
            while len(escape(line[:end], quote=False).encode("utf-16-le")) > 7400:
                end //= 2
            if end < len(line):
                split = line.rfind(" ", end // 2, end)
                if split > 0:
                    end = split + 1
            segment, line = line[:end], line[end:]
            text = escape(segment, quote=False)
            marked = f"<b>{text}</b>" if title else text
            units = len(marked.encode("utf-16-le")) // 2
            if lines and (
                size + len(segment) + (160 if title else 0) > limit or encoded + units > 3800
            ):
                parts.append("\n".join(lines).strip())
                lines, size, encoded = [], 0, 0
            lines.append(marked)
            size += len(segment) + 1
            encoded += units + 1
    if lines:
        parts.append("\n".join(lines).strip())
    return parts or ["Мини-разбор готов ✨"]
