"""
Экспорт отчётов расчётов в TXT и HTML.

Идея отчётов:
- входные параметры должны сохраняться вместе с единицами измерения;
- результаты должны быть “самодостаточны” для вставки в отчёт/письмо;
- HTML делается автономным: при наличии графика изображение встраивается base64.
"""

from __future__ import annotations

import base64
import html
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional


def write_text_report(
    path: Path,
    title: str,
    input_lines: Iterable[str],
    output_lines: Iterable[str],
) -> None:
    # Формируем простой текстовый отчёт. Оставляем структуру одинаковой для всех калькуляторов,
    # чтобы отчёты сравнивались “на глаз” и не требовали пояснений на защите.
    lines = [
        title,
        f"Дата: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "Входные параметры:",
        *[f"- {line}" for line in input_lines],
        "",
        "Результаты:",
        *[f"- {line}" for line in output_lines],
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def write_html_report(
    path: Path,
    title: str,
    input_lines: Iterable[str],
    output_lines: Iterable[str],
    image_png_bytes: Optional[bytes] = None,
) -> None:
    # HTML делаем безопасным для любого текста: всё экранируем через html.escape,
    # иначе в параметрах могут встретиться символы `<`/`&` и сломать разметку.
    esc = html.escape
    ins = "".join(f"<li>{esc(line)}</li>" for line in input_lines)
    outs = "".join(f"<li>{esc(line)}</li>" for line in output_lines)
    img_block = ""
    if image_png_bytes:
        # Встраивание графика в HTML через data URL:
        # - файл остаётся одним документом;
        # - удобно печатать/сохранять в PDF через браузер.
        b64 = base64.standard_b64encode(image_png_bytes).decode("ascii")
        img_block = f'<p><img src="data:image/png;base64,{b64}" alt="График" style="max-width:100%;height:auto;border:1px solid #30363d;border-radius:8px;" /></p>'
    body = f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <title>{esc(title)}</title>
  <style>
    body {{ font-family: Segoe UI, system-ui, sans-serif; background:#0d1117; color:#c9d1d9; margin:2rem; max-width:900px; }}
    h1 {{ color:#58a6ff; font-size:1.25rem; }}
    h2 {{ color:#8b949e; font-size:1rem; margin-top:1.5rem; }}
    ul {{ line-height:1.6; }}
    .meta {{ color:#8b949e; font-size:0.9rem; }}
  </style>
</head>
<body>
  <h1>{esc(title)}</h1>
  <p class="meta">{esc(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}</p>
  <h2>Входные параметры</h2>
  <ul>{ins}</ul>
  <h2>Результаты</h2>
  <ul>{outs}</ul>
  {img_block}
</body>
</html>
"""
    path.write_text(body, encoding="utf-8")
