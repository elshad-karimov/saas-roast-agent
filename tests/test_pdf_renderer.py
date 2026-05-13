from backend.pdf_renderer import markdown_to_pdf_bytes, write_pdf


def test_pdf_starts_with_magic_bytes():
    pdf = markdown_to_pdf_bytes("# Hello\n\nWorld.")
    assert pdf.startswith(b"%PDF"), "Output should start with PDF magic bytes"
    assert b"%%EOF" in pdf[-1024:], "Output should end with EOF marker"


def test_pdf_handles_tables():
    md = """# Report

| Category | Score |
|---|---:|
| Auth | 10 |
| Security | 15 |
"""
    pdf = markdown_to_pdf_bytes(md)
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 1000  # not empty


def test_pdf_handles_code_blocks():
    md = """# Code

```sql
CREATE INDEX ix_foo ON bar(baz);
```
"""
    pdf = markdown_to_pdf_bytes(md)
    assert pdf.startswith(b"%PDF")


def test_pdf_handles_empty_markdown():
    # Should produce a valid (mostly empty) PDF rather than crash
    pdf = markdown_to_pdf_bytes("")
    assert pdf.startswith(b"%PDF")


def test_pdf_handles_long_report(tmp_path):
    # Roughly the shape of a real report
    md = "# Big Report\n\n" + "\n\n".join(
        f"## Section {i}\n\nParagraph with text. " * 5 for i in range(15)
    )
    out = write_pdf(md, tmp_path / "out.pdf")
    assert out.exists()
    assert out.stat().st_size > 5000
