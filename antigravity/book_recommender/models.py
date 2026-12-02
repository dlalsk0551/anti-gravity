"""Data models for books and reading log entries."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import re


def normalize_book_key(title: str, author: str, isbn: str = "") -> str:
    """Build a canonical identifier for deduplicating and excluding read books."""
    clean_isbn = re.sub(r"[^0-9Xx]", "", isbn or "").upper()
    if clean_isbn:
        return f"isbn:{clean_isbn}"
    clean_title = re.sub(r"\s+", "", title or "").lower()
    clean_author = re.sub(r"\s+", "", author or "").lower()
    return f"ta:{clean_title}::{clean_author}"


@dataclass
class Book:
    """Represents a recommended book candidate."""

    title: str
    author: str
    publisher: str
    publish_year: str
    genre_id: str
    genre_path: list[str]
    isbn: str = ""
    class_no: str = ""
    call_no: str = ""
    description: str = ""
    cover_url: str = ""
    source: str = "sample"
    detail_url: str = ""

    @property
    def book_key(self) -> str:
        return normalize_book_key(self.title, self.author, self.isbn)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["book_key"] = self.book_key
        return data

    @classmethod
    def from_dict(cls, data: dict) -> Book:
        return cls(
            title=data.get("title", ""),
            author=data.get("author", ""),
            publisher=data.get("publisher", ""),
            publish_year=str(data.get("publish_year", "")),
            genre_id=data.get("genre_id", ""),
            genre_path=list(data.get("genre_path", [])),
            isbn=data.get("isbn", ""),
            class_no=data.get("class_no", ""),
            call_no=data.get("call_no", ""),
            description=data.get("description", ""),
            cover_url=data.get("cover_url", ""),
            source=data.get("source", "sample"),
            detail_url=data.get("detail_url", ""),
        )


@dataclass
class RecommendationEntry:
    """Represents a logged recommendation and optional completion review."""

    id: str
    book_key: str
    title: str
    author: str
    publisher: str
    publish_year: str
    selected_genre_id: str
    selected_genre_path: list[str]
    matched_genre_id: str
    matched_genre_path: list[str]
    isbn: str
    class_no: str
    source: str
    recommended_at: str
    is_read: bool = False
    read_at: str | None = None
    review: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> RecommendationEntry:
        return cls(
            id=data["id"],
            book_key=data["book_key"],
            title=data["title"],
            author=data.get("author", ""),
            publisher=data.get("publisher", ""),
            publish_year=str(data.get("publish_year", "")),
            selected_genre_id=data.get("selected_genre_id", ""),
            selected_genre_path=list(data.get("selected_genre_path", [])),
            matched_genre_id=data.get("matched_genre_id", ""),
            matched_genre_path=list(data.get("matched_genre_path", [])),
            isbn=data.get("isbn", ""),
            class_no=data.get("class_no", ""),
            source=data.get("source", "sample"),
            recommended_at=data["recommended_at"],
            is_read=bool(data.get("is_read", False)),
            read_at=data.get("read_at"),
            review=data.get("review", ""),
        )
