"""Render a markdown report (review or comparison) as a styled PDF.

Pure-Python pipeline: markdown → HTML → PDF via xhtml2pdf (ReportLab under the hood).
No system dependencies (no Pango, no Cairo, no wkhtmltopdf).
"""

from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path

import markdown
from xhtml2pdf import pisa


_PDF_CSS = """
@page {
  size: letter;
  margin: 0.75in 0.75in 1in 0.75in;
  @frame footer {
    -pdf-frame-content: footerContent;
    bottom: 0.4in;
    margin-left: 0.75in;
    margin-right: 0.75in;
    height: 0.4in;
  }
}

body {
  font-family: Helvetica, Arial, sans-serif;
  font-size: 10pt;
  color: #1f2328;
  line-height: 1.45;
}

h1 {
  font-size: 22pt;
  color: #0e1116;
  margin: 0 0 12pt 0;
  padding-bottom: 6pt;
  border-bottom: 2pt solid #f78166;
}

h2 {
  font-size: 14pt;
  color: #0e1116;
  margin: 18pt 0 6pt 0;
  padding-bottom: 3pt;
  border-bottom: 1pt solid #d0d7de;
}

h3 {
  font-size: 11pt;
  color: #1f2328;
  margin: 12pt 0 4pt 0;
}

p { margin: 4pt 0 6pt 0; }

ul, ol { margin: 4pt 0 8pt 0; padding-left: 16pt; }
li { margin: 1pt 0; }

table {
  border-collapse: collapse;
  width: 100%;
  margin: 6pt 0 10pt 0;
}

th, td {
  border: 0.5pt solid #d0d7de;
  padding: 3pt 6pt;
  text-align: left;
  vertical-align: top;
  font-size: 9pt;
}

th {
  background-color: #f6f8fa;
  font-weight: bold;
}

pre {
  background-color: #f6f8fa;
  padding: 6pt 8pt;
  font-family: Courier, monospace;
  font-size: 8pt;
  border: 0.5pt solid #d0d7de;
  margin: 4pt 0 8pt 0;
}

code {
  font-family: Courier, monospace;
  font-size: 9pt;
  background-color: #f6f8fa;
  padding: 0pt 2pt;
}

pre code {
  padding: 0;
  background-color: transparent;
}

hr {
  border: none;
  border-top: 0.5pt solid #d0d7de;
  margin: 12pt 0;
}

em { font-style: italic; color: #59636e; }
strong { font-weight: bold; }

.footer-text {
  font-size: 8pt;
  color: #59636e;
  text-align: center;
}
"""


_PDF_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>{css}</style>
</head>
<body>
{content}
<div id="footerContent" class="footer-text">SaaS Roast Agent — generated {timestamp}</div>
</body>
</html>
"""


def markdown_to_pdf_bytes(md_text: str) -> bytes:
    """Convert a markdown string to a PDF (bytes). Raises RuntimeError on failure."""
    html_body = markdown.markdown(
        md_text,
        extensions=["extra", "tables", "fenced_code", "sane_lists"],
    )
    full_html = _PDF_TEMPLATE.format(
        css=_PDF_CSS,
        content=html_body,
        timestamp=datetime.utcnow().isoformat(timespec="seconds") + "Z",
    )

    output = io.BytesIO()
    status = pisa.CreatePDF(src=full_html, dest=output, encoding="utf-8")
    if status.err:
        raise RuntimeError(f"PDF generation failed with {status.err} error(s).")
    return output.getvalue()


def write_pdf(md_text: str, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(markdown_to_pdf_bytes(md_text))
    return output_path
