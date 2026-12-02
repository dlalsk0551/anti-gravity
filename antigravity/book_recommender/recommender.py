"""Core recommendation engine with hierarchical random selection and read-book exclusion."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import random

from book_recommender.genres import get_genre_path, get_leaf_genre_ids
from book_recommender.models import Book, RecommendationEntry, normalize_book_key
from book_recommender.nl_api import NationalLibraryClient
from book_recommender.storage import ReadingLogStorage


class NoAvailableBooksError(RuntimeError):
    """Raised when all candidate books in the selected genre tree are already read."""


@dataclass
class RecommendationOutcome:
    """Result of a single book recommendation."""

    book: Book
    log_entry: RecommendationEntry
    fallback_reason: str = ""


def resolve_api_key(storage: ReadingLogStorage, base_dir: Path | None = None) -> tuple[str, str]:
    """Resolve NL Open API key and mode from config, env var, or .env file."""
    config = storage.load_config()
    api_key = config.get("nl_api_key", "").strip()
    api_mode = config.get("api_mode", "auto")

    if not api_key:
        api_key = os.environ.get("NL_API_KEY", "").strip()

    if not api_key:
        env_path = (base_dir or Path(__file__).resolve().parent.parent) / ".env"
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                k, v = stripped.split("=", 1)
                if k.strip() == "NL_API_KEY":
                    api_key = v.strip().strip('"').strip("'")
                    break

    return api_key, api_mode


class BookRecommender:
    """Recommends an unread random book for any node in the genre hierarchy."""

    def __init__(
        self,
        storage: ReadingLogStorage,
        client: NationalLibraryClient | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.storage = storage
        self.client = client
        self.rng = rng or random.Random()

    def _get_client(self) -> tuple[NationalLibraryClient, str]:
        api_key, api_mode = resolve_api_key(self.storage)
        if self.client is not None:
            return self.client, api_mode
        return NationalLibraryClient(api_key=api_key), api_mode

    def recommend(self, genre_id: str, api_mode: str | None = None) -> RecommendationOutcome:
        """Select a random unread book under genre_id (including all child genres) and log it."""
        selected_path = get_genre_path(genre_id)
        leaf_ids = get_leaf_genre_ids(genre_id)
        shuffled_leaves = list(leaf_ids)
        self.rng.shuffle(shuffled_leaves)

        client, configured_mode = self._get_client()
        effective_mode = api_mode or configured_mode
        excluded_keys = self.storage.get_excluded_book_keys()

        last_fallback_reason = ""
        for leaf_id in shuffled_leaves:
            fetch_result = client.fetch_for_leaf(leaf_id, api_mode=effective_mode, rng=self.rng)
            if fetch_result.fallback_reason:
                last_fallback_reason = fetch_result.fallback_reason

            unread = [
                book
                for book in fetch_result.books
                if book.book_key not in excluded_keys
                and normalize_book_key(book.title, book.author, "") not in excluded_keys
            ]
            if unread:
                chosen = self.rng.choice(unread)
                entry = self.storage.log_recommendation(
                    book=chosen,
                    selected_genre_id=genre_id,
                    selected_genre_path=selected_path,
                )
                return RecommendationOutcome(
                    book=chosen,
                    log_entry=entry,
                    fallback_reason=last_fallback_reason,
                )

        raise NoAvailableBooksError(
            "선택하신 범위의 추천 가능한 책이 모두 '읽음' 처리되어 있습니다. "
            "다른 장르를 선택해 주세요."
        )
