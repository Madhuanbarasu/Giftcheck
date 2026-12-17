"""Page-aware chunking.

Chunks never cross a page boundary, so every chunk keeps the exact page number
it came from. Within a page, chunks overlap and try to break at a sentence or
word boundary instead of mid-word.
"""
import re

from giftcheck import config
from giftcheck.models import Chunk

_BREAK = re.compile(r"[.!?;:]\s|\n")


def split_text(text, size=None, overlap=None):
    size = size or config.CHUNK_CHARS
    overlap = config.CHUNK_OVERLAP if overlap is None else overlap
    if overlap >= size:
        raise ValueError("overlap must be smaller than chunk size")
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []

    pieces, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            window = text[start:end]
            # prefer the last sentence break in the second half of the window
            cut = None
            for m in _BREAK.finditer(window):
                if m.end() > size // 2:
                    cut = m.end()
            if cut is None:
                space = window.rfind(" ")
                cut = space if space > size // 2 else None
            if cut:
                end = start + cut
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= len(text):
            break
        nxt = end - overlap
        # start the overlap at a word boundary
        sp = text.find(" ", nxt)
        start = sp + 1 if 0 <= sp < end else max(nxt, start + 1)
    return pieces


def chunk_pages(doc_id, pages, size=None, overlap=None):
    """pages: list[Page]. Low-text pages are skipped (nothing reliable to index)."""
    chunks = []
    for page in pages:
        if page.low_text:
            continue
        for i, piece in enumerate(split_text(page.text, size, overlap)):
            chunks.append(Chunk(chunk_id=f"{doc_id}-p{page.number:03d}-c{i:02d}",
                                doc_id=doc_id, page=page.number, chunk_index=i, text=piece))
    return chunks
