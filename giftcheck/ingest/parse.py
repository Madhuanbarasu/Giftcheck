"""Text extraction with exact page numbers.

PyMuPDF is the main parser. If it is missing or blocked (for example by Windows
Smart App Control), pypdf is used instead. Pages with almost no text are flagged
as "low text": usually scanned images, which need OCR before they can be used.
Nothing here raises on a bad file; problems are reported in ExtractionReport.
"""
from pathlib import Path

from giftcheck import config
from giftcheck.models import ExtractionReport, Page


def _clean(text):
    lines = [" ".join(line.split()) for line in (text or "").splitlines()]
    return "\n".join(line for line in lines if line)


def _with_pymupdf(path):
    import pymupdf  # noqa: WPS433 (optional import)
    pages = []
    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            raise ValueError("PDF is password-protected")
        for i, page in enumerate(doc):
            pages.append((i + 1, page.get_text("text"), len(page.get_images(full=False))))
    return pages


def _with_pypdf(path):
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        raise ValueError("PDF is password-protected")
    out = []
    for i, page in enumerate(reader.pages):
        try:
            images = len(page.images)
        except Exception:
            images = 0
        out.append((i + 1, page.extract_text() or "", images))
    return out


def _txt_pages(path):
    """Plain-text test documents: a line '=== PAGE n ===' starts page n."""
    pages, num, buf = [], 1, []
    for line in Path(path).read_text(encoding="utf-8").splitlines(keepends=True):
        if line.startswith("=== PAGE"):
            if buf:
                pages.append((num, "".join(buf), 0))
            num, buf = int(line.split()[2]), []
        else:
            buf.append(line)
    if buf:
        pages.append((num, "".join(buf), 0))
    return pages


def available_parsers():
    found = []
    try:
        import pymupdf  # noqa: F401
        found.append("pymupdf")
    except Exception:
        pass
    try:
        import pypdf  # noqa: F401
        found.append("pypdf")
    except Exception:
        pass
    return found


def extract(path, low_text_chars=None):
    """Extract every page. Returns an ExtractionReport (never raises)."""
    path = Path(path)
    low = config.LOW_TEXT_CHARS if low_text_chars is None else low_text_chars
    report = ExtractionReport(file_name=path.name, ok=False)

    if not path.exists():
        report.error = "File not found"
        return report

    raw, errors = None, []
    if path.suffix.lower() == ".txt":
        raw, report.parser = _txt_pages(path), "txt"
    elif path.suffix.lower() == ".pdf":
        for name, fn in (("pymupdf", _with_pymupdf), ("pypdf", _with_pypdf)):
            try:
                raw, report.parser = fn(path), name
                break
            except ImportError as e:
                errors.append(f"{name} not available ({e})")
            except OSError as e:  # DLL blocked by Application Control, etc.
                errors.append(f"{name} could not load ({e})")
            except Exception as e:  # corrupt or encrypted file
                errors.append(f"{name}: {e}")
                if "password" in str(e).lower():
                    break
    else:
        report.error = f"Unsupported file type: {path.suffix or 'none'}"
        return report

    if raw is None:
        report.error = "; ".join(errors) or "Extraction failed"
        return report
    if not raw:
        report.error = "Document has no pages"
        return report

    for number, text, _images in raw:
        text = _clean(text)
        page = Page(number=number, text=text, low_text=len(text) < low)
        report.pages.append(page)
        if page.low_text:
            report.low_text_pages.append(number)
    report.page_count = len(report.pages)

    if not report.text_pages:
        report.error = ("No extractable text on any page: probably a scanned PDF. "
                        "Run OCR on it first (e.g. ocrmypdf) or choose a text PDF.")
        return report
    report.ok = True
    return report
