"""Persistent storage for recommendation logs, read marks, reviews, and settings."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import uuid

from book_recommender.models import Book, RecommendationEntry, normalize_book_key


def now_iso() -> str:
    """Return local ISO-8601 timestamp without microseconds."""
    return datetime.now().replace(microsecond=0).isoformat()


class ReadingLogStorage:
    """Manages reading log JSON, human-readable .log file, and local app config."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir or (Path(__file__).resolve().parent.parent / "data")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.json_path = self.data_dir / "reading_log.json"
        self.text_log_path = self.data_dir / "recommendations.log"
        self.config_path = self.data_dir / "config.json"

    def load_entries(self) -> list[RecommendationEntry]:
        """Load all logged recommendation entries (newest first)."""
        if not self.json_path.exists():
            return []
        with self.json_path.open("r", encoding="utf-8") as fp:
            raw = json.load(fp)
        entries = [RecommendationEntry.from_dict(item) for item in raw]
        entries.sort(key=lambda e: e.recommended_at, reverse=True)
        return entries

    def _save_entries(self, entries: list[RecommendationEntry]) -> None:
        with self.json_path.open("w", encoding="utf-8") as fp:
            json.dump([e.to_dict() for e in entries], fp, ensure_ascii=False, indent=2)

    def _append_text_log(self, line: str) -> None:
        with self.text_log_path.open("a", encoding="utf-8") as fp:
            fp.write(line.rstrip() + "\n")

    def log_recommendation(
        self,
        book: Book,
        selected_genre_id: str,
        selected_genre_path: list[str],
    ) -> RecommendationEntry:
        """Record a recommended book to both JSON store and recommendations.log."""
        entries = self.load_entries()
        entry = RecommendationEntry(
            id=uuid.uuid4().hex[:12],
            book_key=book.book_key,
            title=book.title,
            author=book.author,
            publisher=book.publisher,
            publish_year=book.publish_year,
            selected_genre_id=selected_genre_id,
            selected_genre_path=selected_genre_path,
            matched_genre_id=book.genre_id,
            matched_genre_path=book.genre_path,
            isbn=book.isbn,
            class_no=book.class_no,
            source=book.source,
            recommended_at=now_iso(),
            is_read=False,
            read_at=None,
            review="",
        )
        entries.insert(0, entry)
        self._save_entries(entries)

        selected_str = " > ".join(selected_genre_path)
        matched_str = " > ".join(book.genre_path)
        self._append_text_log(
            f"[{entry.recommended_at}] [선정] {entry.title} / {entry.author} "
            f"(선택: {selected_str} | 실제 장르: {matched_str} | 출처: {entry.source})"
        )
        return entry

    def mark_as_read(self, entry_id: str, review: str = "") -> RecommendationEntry:
        """Mark a logged book as read along with a short review."""
        entries = self.load_entries()
        target: RecommendationEntry | None = None
        for entry in entries:
            if entry.id == entry_id:
                target = entry
                break
        if target is None:
            raise ValueError(f"해당 추천 로그를 찾을 수 없습니다: {entry_id}")

        target.is_read = True
        target.read_at = now_iso()
        target.review = (review or "").strip()
        self._save_entries(entries)

        review_note = f" | 감상평: {target.review}" if target.review else ""
        self._append_text_log(
            f"[{target.read_at}] [완독] {target.title} / {target.author}{review_note}"
        )
        return target

    def get_excluded_book_keys(self) -> set[str]:
        """Return canonical keys of all books marked as read."""
        excluded: set[str] = set()
        for entry in self.load_entries():
            if entry.is_read:
                excluded.add(entry.book_key)
                excluded.add(normalize_book_key(entry.title, entry.author, ""))
        return excluded

    def is_book_read(self, book: Book) -> bool:
        """Check whether a candidate book has already been marked as read."""
        excluded = self.get_excluded_book_keys()
        ta_key = normalize_book_key(book.title, book.author, "")
        return book.book_key in excluded or ta_key in excluded

    def load_config(self) -> dict[str, str]:
        """Load persisted API configuration."""
        if not self.config_path.exists():
            return {"nl_api_key": "", "api_mode": "auto"}
        with self.config_path.open("r", encoding="utf-8") as fp:
            data = json.load(fp)
        return {
            "nl_api_key": str(data.get("nl_api_key", "")),
            "api_mode": str(data.get("api_mode", "auto")),
        }

    def save_config(self, nl_api_key: str, api_mode: str = "auto") -> dict[str, str]:
        """Persist API configuration locally."""
        config = {
            "nl_api_key": (nl_api_key or "").strip(),
            "api_mode": api_mode if api_mode in {"auto", "search", "saseo", "sample"} else "auto",
        }
        with self.config_path.open("w", encoding="utf-8") as fp:
            json.dump(config, fp, ensure_ascii=False, indent=2)
        return config
