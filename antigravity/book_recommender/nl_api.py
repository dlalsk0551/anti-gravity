"""Client for National Library of Korea Open API and local sample dataset."""

from __future__ import annotations

from dataclasses import dataclass
from html import unescape
import json
from pathlib import Path
import random
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from book_recommender.genres import get_genre, get_genre_path
from book_recommender.models import Book

SEARCH_API_URL = "https://www.nl.go.kr/NL/search/openApi/search.do"
SASEO_API_URL = "https://nl.go.kr/NL/search/openApi/saseoApi.do"
DEFAULT_TIMEOUT = 8.0
HTML_TAG_RE = re.compile(r"<[^>]+>")


def strip_html(text: str | None) -> str:
    """Remove inline HTML tags and normalize whitespace."""
    if not text:
        return ""
    cleaned = HTML_TAG_RE.sub("", str(text))
    return re.sub(r"\s+", " ", unescape(cleaned)).strip()


def extract_year(pub_info: str, fallback: str = "") -> str:
    """Extract a 4-digit publication year from publisher metadata."""
    if fallback and re.fullmatch(r"\d{4}", str(fallback).strip()):
        return str(fallback).strip()
    match = re.search(r"(19|20)\d{2}", pub_info or "")
    return match.group(0) if match else ""


@dataclass
class FetchResult:
    """Result returned by fetching candidates for a leaf genre."""

    books: list[Book]
    source: str
    fallback_reason: str = ""


class NationalLibraryClient:
    """Fetches book candidates from National Library of Korea Open APIs or local samples."""

    def __init__(
        self,
        api_key: str = "",
        sample_path: Path | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        urlopen_fn: Any = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.sample_path = sample_path or (
            Path(__file__).resolve().parent.parent / "data" / "sample_books.json"
        )
        self.timeout = timeout
        self._urlopen = urlopen_fn or urlopen

    def fetch_for_leaf(
        self,
        leaf_genre_id: str,
        api_mode: str = "auto",
        rng: random.Random | None = None,
    ) -> FetchResult:
        """Fetch books for a specific leaf genre.

        api_mode:
            - "auto": Use NL search.do when api_key is configured, else sample dataset.
            - "search": Use NL 소장자료 검색 API (search.do).
            - "saseo": Use NL 사서추천도서 API (saseoApi.do).
            - "sample": Use local curated sample dataset.
        """
        rng = rng or random.Random()

        if api_mode == "sample" or (api_mode == "auto" and not self.api_key):
            reason = "" if api_mode == "sample" else "국립중앙도서관 Open API 키가 설정되지 않아 기본 도서 데이터를 사용했습니다."
            return FetchResult(
                books=self.load_sample_books(leaf_genre_id),
                source="sample",
                fallback_reason=reason,
            )

        if not self.api_key:
            return FetchResult(
                books=self.load_sample_books(leaf_genre_id),
                source="sample",
                fallback_reason="API 키가 비어 있어 기본 도서 데이터로 대체했습니다.",
            )

        try:
            if api_mode == "saseo":
                books = self._fetch_saseo_api(leaf_genre_id, rng=rng)
                source = "nl_saseo_api"
            else:
                books = self._fetch_search_api(leaf_genre_id, rng=rng)
                source = "nl_search_api"

            if books:
                return FetchResult(books=books, source=source)

            return FetchResult(
                books=self.load_sample_books(leaf_genre_id),
                source="sample",
                fallback_reason="국립중앙도서관 Open API 응답에서 조건에 맞는 도서를 찾지 못해 기본 도서 데이터를 사용했습니다.",
            )
        except (URLError, HTTPError, TimeoutError, ValueError, ET.ParseError, json.JSONDecodeError) as exc:
            return FetchResult(
                books=self.load_sample_books(leaf_genre_id),
                source="sample",
                fallback_reason=f"국립중앙도서관 Open API 호출에 실패하여 기본 도서 데이터를 사용했습니다 ({exc}).",
            )

    def _http_get(self, base_url: str, params: dict[str, Any]) -> bytes:
        query = urlencode(params)
        url = f"{base_url}?{query}"
        request = Request(url, headers={"User-Agent": "AntiGravity-BookRecommender/1.0"})
        with self._urlopen(request, timeout=self.timeout) as resp:
            return resp.read()

    def _fetch_search_api(self, leaf_genre_id: str, rng: random.Random) -> list[Book]:
        node = get_genre(leaf_genre_id)
        keyword = rng.choice(node.keywords)
        page_num = rng.randint(1, 3)

        raw = self._http_get(
            SEARCH_API_URL,
            {
                "key": self.api_key,
                "apiType": "json",
                "category": "도서",
                "pageNum": page_num,
                "pageSize": 30,
                "kwd": keyword,
            },
        )
        payload = json.loads(raw.decode("utf-8"))
        return self.parse_search_json(payload, leaf_genre_id)

    @staticmethod
    def parse_search_json(payload: dict[str, Any], leaf_genre_id: str) -> list[Book]:
        """Parse JSON output from nl.go.kr/NL/search/openApi/search.do."""
        node = get_genre(leaf_genre_id)
        genre_path = get_genre_path(leaf_genre_id)

        error_msg = payload.get("errorMsg") or payload.get("ERR_MESSAGE")
        if error_msg:
            raise ValueError(str(error_msg))

        docs = payload.get("result") or payload.get("docs") or []
        if isinstance(docs, dict):
            docs = [docs]

        all_books: list[Book] = []
        kdc_matched: list[Book] = []

        for item in docs:
            title = strip_html(item.get("titleInfo") or item.get("title"))
            if not title:
                continue
            author = strip_html(item.get("authorInfo") or item.get("author")) or "저자 미상"
            pub_info = strip_html(item.get("pubInfo") or item.get("publisher"))
            year = extract_year(pub_info, str(item.get("pubYearInfo", "")))
            isbn = strip_html(item.get("isbn") or item.get("isbn13"))
            class_no = strip_html(item.get("classNo"))
            call_no = strip_html(item.get("callNo"))
            kdc_name = strip_html(item.get("kdcName1s"))
            detail_link = strip_html(item.get("detailLink"))
            if detail_link and detail_link.startswith("/"):
                detail_link = f"https://www.nl.go.kr{detail_link}"

            desc_parts = [p for p in (kdc_name, item.get("typeName")) if p]
            description = f"국립중앙도서관 소장자료 ({', '.join(desc_parts)})" if desc_parts else "국립중앙도서관 소장자료"

            book = Book(
                title=title,
                author=author,
                publisher=pub_info or "출판사 미상",
                publish_year=year,
                genre_id=leaf_genre_id,
                genre_path=genre_path,
                isbn=isbn,
                class_no=class_no,
                call_no=call_no,
                description=description,
                cover_url=strip_html(item.get("imageUrl")),
                source="nl_search_api",
                detail_url=detail_link,
            )
            all_books.append(book)

            if class_no and any(class_no.startswith(prefix) for prefix in node.kdc_prefixes):
                kdc_matched.append(book)

        return kdc_matched if kdc_matched else all_books

    def _fetch_saseo_api(self, leaf_genre_id: str, rng: random.Random) -> list[Book]:
        node = get_genre(leaf_genre_id)
        params: dict[str, Any] = {
            "key": self.api_key,
            "startRowNumApi": 1,
            "endRowNumApi": 40,
        }
        if node.saseo_dr_code:
            params["drCode"] = node.saseo_dr_code

        raw = self._http_get(SASEO_API_URL, params)
        books = self.parse_saseo_xml(raw, leaf_genre_id)
        rng.shuffle(books)
        return books

    @staticmethod
    def parse_saseo_xml(xml_bytes: bytes, leaf_genre_id: str) -> list[Book]:
        """Parse XML output from nl.go.kr/NL/search/openApi/saseoApi.do."""
        node = get_genre(leaf_genre_id)
        genre_path = get_genre_path(leaf_genre_id)
        root = ET.fromstring(xml_bytes)

        error_node = root.find(".//errorMsg")
        if error_node is not None and error_node.text:
            raise ValueError(error_node.text.strip())

        all_books: list[Book] = []
        keyword_matched: list[Book] = []
        match_terms = [node.name.lower(), *(k.lower() for k in node.keywords)]

        for item in root.findall(".//list"):
            title = strip_html(item.findtext("recom_title"))
            if not title:
                continue
            author = strip_html(item.findtext("recom_author")) or "저자 미상"
            publisher = strip_html(item.findtext("recom_publisher")) or "출판사 미상"
            year = extract_year("", item.findtext("publish_year") or "")
            isbn = strip_html(item.findtext("recome_isbn") or item.findtext("recom_isbn"))
            call_no = strip_html(item.findtext("recom_callno"))
            contents = strip_html(item.findtext("recom_contents"))
            cover_url = strip_html(item.findtext("recom_file_path"))
            recom_no = strip_html(item.findtext("recom_no"))
            detail_url = (
                f"https://www.nl.go.kr/NL/contents/N20401010000.do?schM=view&id={recom_no}"
                if recom_no
                else ""
            )

            book = Book(
                title=title,
                author=author,
                publisher=publisher,
                publish_year=year,
                genre_id=leaf_genre_id,
                genre_path=genre_path,
                isbn=isbn,
                class_no=call_no.split("-")[0] if call_no else "",
                call_no=call_no,
                description=contents[:300] + ("..." if len(contents) > 300 else ""),
                cover_url=cover_url,
                source="nl_saseo_api",
                detail_url=detail_url,
            )
            all_books.append(book)

            haystack = f"{title} {contents}".lower()
            if any(term in haystack for term in match_terms):
                keyword_matched.append(book)

        return keyword_matched if keyword_matched else all_books

    def load_sample_books(self, leaf_genre_id: str) -> list[Book]:
        """Load built-in sample books matching a leaf genre."""
        if not self.sample_path.exists():
            return []
        with self.sample_path.open("r", encoding="utf-8") as fp:
            raw_items = json.load(fp)
        genre_path = get_genre_path(leaf_genre_id)
        books: list[Book] = []
        for item in raw_items:
            if item.get("genre_id") != leaf_genre_id:
                continue
            item_copy = dict(item)
            item_copy.setdefault("genre_path", genre_path)
            item_copy.setdefault("source", "sample")
            books.append(Book.from_dict(item_copy))
        return books
