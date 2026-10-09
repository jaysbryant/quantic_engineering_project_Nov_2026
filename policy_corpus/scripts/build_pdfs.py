"""Build PDF copies of the Markdown policy corpus.

Each Markdown file in policy_corpus/markdown has YAML front matter
(doc_id, title, version, effective_date, owner, applies_to, related).
This script renders a metadata block, the company logo, and the body
to HTML with pandoc, then prints the HTML to PDF with wkhtmltopdf.
The PDFs keep real text so that ingestion can parse them.

Usage: python policy_corpus/scripts/build_pdfs.py
Needs: pandoc, wkhtmltopdf, PyYAML, pypdf, reportlab
"""
import html
import io
import pathlib
import subprocess
import tempfile

import yaml
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas

ROOT = pathlib.Path(__file__).resolve().parents[1]
MD_DIR = ROOT / "markdown"
PDF_DIR = ROOT / "pdf"
LOGO = ROOT / "assets" / "geddes_logo.jpg"

CSS = """
body { font-family: 'DejaVu Sans', Arial, sans-serif; font-size: 10.5pt; line-height: 1.45; color: #1a1a1a; }
.logo { width: 210px; margin-bottom: 10px; }
h1 { font-size: 19pt; margin: 6px 0 10px 0; border-bottom: 2px solid #1a1a1a; padding-bottom: 6px; }
h2 { font-size: 13.5pt; margin-top: 20px; page-break-after: avoid; }
h3 { font-size: 11.5pt; margin-top: 14px; page-break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 12px 0; page-break-inside: auto; }
tr { page-break-inside: avoid; }
th, td { border: 1px solid #9a9a9a; padding: 4px 6px; vertical-align: top; text-align: left; font-size: 9.5pt; }
th { background: #e8e8e8; }
table.meta td { font-size: 9pt; border: none; padding: 2px 6px 2px 0; }
table.meta { width: auto; margin-bottom: 4px; }
blockquote { margin: 8px 0; padding: 6px 10px; background: #f3f3f3; border-left: 3px solid #777; font-size: 9pt; }
code { font-size: 9.5pt; }
"""


def split_front_matter(text):
    _, fm, body = text.split("---", 2)
    return yaml.safe_load(fm), body


def build(md_path, tmp):
    meta, body = split_front_matter(md_path.read_text(encoding="utf-8"))
    body_html = subprocess.run(
        ["pandoc", "-f", "gfm", "-t", "html"],
        input=body, capture_output=True, text=True, check=True,
    ).stdout
    rows = [
        ("Document ID", meta["doc_id"]),
        ("Version", meta["version"]),
        ("Effective date", meta["effective_date"]),
        ("Last reviewed", meta["last_reviewed"]),
        ("Owner", meta["owner"]),
        ("Applies to", meta["applies_to"]),
        ("Related policies", ", ".join(meta.get("related", []))),
    ]
    meta_html = "".join(
        f"<tr><td><b>{html.escape(k)}</b></td><td>{html.escape(str(v))}</td></tr>"
        for k, v in rows
    )
    page = f"""<!doctype html><html><head><meta charset="utf-8">
<title>{html.escape(meta['doc_id'])} {html.escape(meta['title'])}</title>
<style>{CSS}</style></head><body>
<img class="logo" src="file://{LOGO}">
<table class="meta">{meta_html}</table>
{body_html}
</body></html>"""
    html_path = pathlib.Path(tmp) / (md_path.stem + ".html")
    html_path.write_text(page, encoding="utf-8")
    pdf_path = PDF_DIR / (md_path.stem + ".pdf")
    header = f"Geddes and Company | {meta['doc_id']} {meta['title']} | v{meta['version']}"
    subprocess.run(
        [
            "wkhtmltopdf", "--quiet", "--enable-local-file-access",
            "--page-size", "Letter",
            "--margin-top", "18mm", "--margin-bottom", "18mm",
            "--margin-left", "18mm", "--margin-right", "18mm",
            "--title", f"{meta['doc_id']} {meta['title']}",
            str(html_path), str(pdf_path),
        ],
        check=True, stderr=subprocess.DEVNULL,
    )
    stamp(pdf_path, header)
    return pdf_path


def stamp(pdf_path, header):
    """Add a running header and a page-number footer to every page."""
    reader = PdfReader(str(pdf_path))
    writer = PdfWriter()
    total = len(reader.pages)
    for i, page in enumerate(reader.pages, start=1):
        w = float(page.mediabox.width)
        h = float(page.mediabox.height)
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(w, h))
        c.setFont("Helvetica", 7)
        c.setFillGray(0.35)
        c.drawString(51, h - 30, header)
        c.line(51, h - 34, w - 51, h - 34)
        c.drawString(51, 26, "Synthetic document for an academic project. Internal use.")
        c.drawRightString(w - 51, 26, f"Page {i} of {total}")
        c.save()
        buf.seek(0)
        page.merge_page(PdfReader(buf).pages[0])
        writer.add_page(page)
    writer.add_metadata({"/Title": header, "/Author": "Geddes and Company People Operations"})
    with open(pdf_path, "wb") as f:
        writer.write(f)


def main():
    PDF_DIR.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for md in sorted(MD_DIR.glob("POL-*.md")):
            print("built", build(md, tmp).name)


if __name__ == "__main__":
    main()
