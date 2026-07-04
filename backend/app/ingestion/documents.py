"""
PDF / DOCX / PPTX ingestion — extracts text (+ tables where feasible),
preserving page/slide numbers for citations.
"""
from typing import List, Dict
import io
import pdfplumber
from docx import Document as DocxDocument
from pptx import Presentation


def parse_pdf(content: bytes) -> List[Dict]:
    """Returns list of {text, metadata: {page}}"""
    pages = []
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            tables = page.extract_tables()
            table_text = ""
            for t in tables or []:
                for row in t:
                    table_text += " | ".join(str(c) if c else "" for c in row) + "\n"
            full_text = (text + "\n" + table_text).strip()
            if full_text:
                pages.append({"text": full_text, "metadata": {"page": i}})
    return pages


def parse_docx(content: bytes) -> List[Dict]:
    doc = DocxDocument(io.BytesIO(content))
    blocks = []
    buf = []
    para_count = 0
    for para in doc.paragraphs:
        if para.text.strip():
            buf.append(para.text)
            para_count += 1
        # roughly group every ~25 paragraphs into a "page" for citation purposes
        if para_count and para_count % 25 == 0:
            blocks.append({"text": "\n".join(buf), "metadata": {"page": len(blocks) + 1}})
            buf = []
    if buf:
        blocks.append({"text": "\n".join(buf), "metadata": {"page": len(blocks) + 1}})

    # tables
    for ti, table in enumerate(doc.tables, start=1):
        rows_text = []
        for row in table.rows:
            rows_text.append(" | ".join(cell.text for cell in row.cells))
        if rows_text:
            blocks.append({"text": "\n".join(rows_text), "metadata": {"page": f"table-{ti}"}})

    return blocks


def parse_pptx(content: bytes) -> List[Dict]:
    prs = Presentation(io.BytesIO(content))
    slides = []
    for i, slide in enumerate(prs.slides, start=1):
        texts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    line = "".join(run.text for run in para.runs)
                    if line.strip():
                        texts.append(line)
            if shape.has_table:
                for row in shape.table.rows:
                    texts.append(" | ".join(cell.text for cell in row.cells))
        if texts:
            slides.append({"text": "\n".join(texts), "metadata": {"slide": i}})
    return slides
