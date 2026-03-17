import os
import re
import pytesseract
from pdf2image import convert_from_path
from PIL import Image
from datetime import datetime


# ── helpers ────────────────────────────────────────────────────────────────

def _extract_text_from_image(image: Image.Image, lang: str = "por") -> str:
    return pytesseract.image_to_string(image, lang=lang)


def _extract_text_from_pdf(pdf_path: str, lang: str = "por") -> list[dict]:
    """Convert each PDF page to an image and run OCR.

    Returns a list of dicts:  [{"page": 1, "text": "..."}, ...]
    """
    pages = convert_from_path(pdf_path, dpi=300)
    results = []
    for i, page in enumerate(pages, start=1):
        text = _extract_text_from_image(page, lang=lang)
        results.append({"page": i, "text": text})
    return results


def _extract_text_from_image_file(image_path: str, lang: str = "por") -> list[dict]:
    image = Image.open(image_path)
    text = _extract_text_from_image(image, lang=lang)
    return [{"page": 1, "text": text}]


# ── public API ──────────────────────────────────────────────────────────────

def extract_text(file_path: str, lang: str = "por") -> list[dict]:
    """Extract text from a PDF or image file.

    Returns a list of dicts:  [{"page": 1, "text": "..."}, ...]
    """
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return _extract_text_from_pdf(file_path, lang=lang)
    elif ext in (".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".gif"):
        return _extract_text_from_image_file(file_path, lang=lang)
    else:
        raise ValueError(f"Unsupported file type: {ext}")


# ── judicial-specific parsers ───────────────────────────────────────────────

_DATE_RE = re.compile(
    r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})\b"
)

_DEADLINE_KEYWORDS = [
    "prazo", "vencimento", "data limite", "data final",
    "intimação", "citação", "publicação", "despacho",
]

_PROCESS_RE = re.compile(
    r"\b(\d{7}[-\.\s]?\d{2}[-\.\s]?\d{4}[-\.\s]?\d{1}[-\.\s]?\d{2}[-\.\s]?\d{4})\b"
)


def parse_dates(text: str) -> list[str]:
    """Return all date strings found in *text* normalised to DD/MM/YYYY."""
    dates = []
    for m in _DATE_RE.finditer(text):
        day, month, year = m.group(1), m.group(2), m.group(3)
        if len(year) == 2:
            year = "20" + year
        try:
            dt = datetime(int(year), int(month), int(day))
            dates.append(dt.strftime("%d/%m/%Y"))
        except ValueError:
            pass
    return list(dict.fromkeys(dates))  # deduplicate, preserve order


def parse_process_number(text: str) -> list[str]:
    """Return all CNJ process numbers found in *text*."""
    raw = _PROCESS_RE.findall(text)
    return list(dict.fromkeys(raw))


def parse_deadline_context(text: str) -> list[dict]:
    """Return sentences that contain deadline-related keywords together with
    any dates found in those sentences.
    """
    results = []
    for line in text.splitlines():
        lower = line.lower()
        if any(kw in lower for kw in _DEADLINE_KEYWORDS):
            dates = parse_dates(line)
            results.append({"line": line.strip(), "dates": dates})
    return results


def analyse_document(file_path: str, lang: str = "por") -> dict:
    """Full pipeline: OCR → structured data extraction.

    Returns:
        {
            "file": str,
            "pages": int,
            "full_text": str,
            "dates": [...],
            "process_numbers": [...],
            "deadline_lines": [...],
        }
    """
    pages_data = extract_text(file_path, lang=lang)
    full_text = "\n\n".join(p["text"] for p in pages_data)

    return {
        "file": os.path.basename(file_path),
        "pages": len(pages_data),
        "full_text": full_text,
        "dates": parse_dates(full_text),
        "process_numbers": parse_process_number(full_text),
        "deadline_lines": parse_deadline_context(full_text),
        "pages_text": pages_data,
    }
