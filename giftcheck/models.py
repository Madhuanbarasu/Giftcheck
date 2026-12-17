"""Plain data objects shared across phases."""
from dataclasses import asdict, dataclass, field
from typing import Optional


@dataclass
class Page:
    number: int            # 1-based, matches what a PDF viewer shows
    text: str
    low_text: bool = False  # probably scanned / image-only, or nearly empty


@dataclass
class ExtractionReport:
    file_name: str
    ok: bool
    parser: str = ""                 # "pymupdf" | "pypdf" | "txt"
    pages: list = field(default_factory=list)   # list[Page]
    page_count: int = 0
    low_text_pages: list = field(default_factory=list)
    error: str = ""

    @property
    def text_pages(self):
        return [p for p in self.pages if not p.low_text]


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    page: int
    chunk_index: int
    text: str


@dataclass
class DocumentRecord:
    doc_id: str
    file_name: str
    sha256: str
    status: str                      # verified | pending | modified | unverified | duplicate | failed
    collection: str = ""             # trusted | untrusted | ""
    doc_name: str = ""
    source_url: str = ""
    issuing_authority: str = ""
    publication_date: str = ""
    verified_by: str = ""
    verification_method: str = ""
    size_bytes: int = 0
    pages: int = 0
    pages_low_text: int = 0
    chunks: int = 0
    duplicate_of: str = ""
    note: str = ""
    registered_at: str = ""
    last_checked_at: str = ""
    history: list = field(default_factory=list)
    parser: Optional[str] = None

    def to_dict(self):
        return asdict(self)
