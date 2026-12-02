"""Unit and integration tests for the hierarchical book recommender."""

from __future__ import annotations

import io
import json
from pathlib import Path
import random
import tempfile
import unittest

from book_recommender.genres import GENRE_TREE, get_genre, get_leaf_genre_ids
from book_recommender.nl_api import NationalLibraryClient
from book_recommender.recommender import BookRecommender, NoAvailableBooksError
from book_recommender.storage import ReadingLogStorage
from book_recommender.web import make_handler


class _FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._buf = io.BytesIO(body)

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *args) -> None:
        return None


class GenreHierarchyTests(unittest.TestCase):
    def test_genre_hierarchy_matches_specification(self) -> None:
        lit_children = [get_genre(cid).name for cid in get_genre("literature").children]
        self.assertEqual(lit_children, ["소설", "시", "에세이", "희곡"])

        nf_children = [get_genre(cid).name for cid in get_genre("nonfiction").children]
        self.assertEqual(nf_children, ["역사", "철학", "과학", "경제경영", "인문사회"])

        novel_children = [get_genre(cid).name for cid in get_genre("novel").children]
        self.assertEqual(novel_children, ["추리", "SF", "로맨스", "판타지", "역사"])

        for gid, node in GENRE_TREE.items():
            if gid not in {"literature", "nonfiction", "novel"}:
                self.assertTrue(node.is_leaf, f"{gid} should not have child genres")

    def test_parent_expands_to_all_descendant_leaves(self) -> None:
        self.assertEqual(
            set(get_leaf_genre_ids("novel")),
            {"mystery", "sf", "romance", "fantasy", "history_novel"},
        )
        self.assertEqual(
            set(get_leaf_genre_ids("literature")),
            {"mystery", "sf", "romance", "fantasy", "history_novel", "poetry", "essay", "drama"},
        )
        self.assertEqual(
            set(get_leaf_genre_ids("nonfiction")),
            {"history_nf", "philosophy", "science", "economy", "humanities"},
        )


class RecommenderAndLogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp_dir.name)
        self.storage = ReadingLogStorage(data_dir=self.data_dir)
        self.recommender = BookRecommender(storage=self.storage, rng=random.Random(42))

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_recommend_parent_genre_logs_result(self) -> None:
        outcome = self.recommender.recommend("literature")
        self.assertIn(outcome.book.genre_id, set(get_leaf_genre_ids("literature")))
        self.assertEqual(outcome.log_entry.selected_genre_id, "literature")
        self.assertEqual(outcome.log_entry.title, outcome.book.title)

        entries = self.storage.load_entries()
        self.assertEqual(len(entries), 1)
        self.assertFalse(entries[0].is_read)
        self.assertTrue(self.storage.text_log_path.exists())
        log_text = self.storage.text_log_path.read_text(encoding="utf-8")
        self.assertIn(outcome.book.title, log_text)

    def test_recommend_novel_parent_picks_from_novel_subgenres(self) -> None:
        outcome = self.recommender.recommend("novel")
        self.assertIn(outcome.book.genre_id, set(get_leaf_genre_ids("novel")))
        self.assertEqual(outcome.log_entry.selected_genre_path, ["문학", "소설"])

    def test_marked_read_books_are_excluded_with_review(self) -> None:
        seen_titles: set[str] = set()
        for idx in range(4):
            outcome = self.recommender.recommend("sf")
            self.assertNotIn(outcome.book.title, seen_titles)
            seen_titles.add(outcome.book.title)
            updated = self.storage.mark_as_read(
                outcome.log_entry.id,
                review=f"SF 완독 감상평 #{idx + 1}",
            )
            self.assertTrue(updated.is_read)
            self.assertEqual(updated.review, f"SF 완독 감상평 #{idx + 1}")

        with self.assertRaises(NoAvailableBooksError):
            self.recommender.recommend("sf")

        # Parent genre 'novel' should still succeed using non-SF subgenres
        next_outcome = self.recommender.recommend("novel")
        self.assertNotEqual(next_outcome.book.genre_id, "sf")


class NationalLibraryApiClientTests(unittest.TestCase):
    def test_search_api_json_parsing_and_kdc_filtering(self) -> None:
        payload = {
            "total": 2,
            "result": [
                {
                    "titleInfo": "<b>우주</b>의 끝에서 만난 SF",
                    "authorInfo": "홍길동 지음",
                    "pubInfo": "미래출판사, 2023",
                    "isbn": "9791100000001",
                    "classNo": "813.7",
                    "kdcName1s": "문학",
                    "detailLink": "/NL/contents/search.do?id=1",
                },
                {
                    "titleInfo": "SF 영화 촬영 기술",
                    "authorInfo": "김철수",
                    "pubInfo": "영상사, 2020",
                    "isbn": "9791100000002",
                    "classNo": "688.2",
                    "kdcName1s": "예술",
                },
            ],
        }

        def fake_urlopen(request, timeout=8.0):
            return _FakeResponse(json.dumps(payload).encode("utf-8"))

        client = NationalLibraryClient(api_key="dummy-key", urlopen_fn=fake_urlopen)
        result = client.fetch_for_leaf("sf", api_mode="search", rng=random.Random(1))
        self.assertEqual(result.source, "nl_search_api")
        self.assertEqual(len(result.books), 1)
        self.assertEqual(result.books[0].title, "우주의 끝에서 만난 SF")
        self.assertEqual(result.books[0].publish_year, "2023")
        self.assertEqual(
            result.books[0].detail_url,
            "https://www.nl.go.kr/NL/contents/search.do?id=1",
        )

    def test_saseo_api_xml_parsing(self) -> None:
        xml_bytes = """<?xml version="1.0" encoding="UTF-8"?>
<root>
  <totalCount>1</totalCount>
  <list>
    <recom_no>991</recom_no>
    <recom_title>별빛 추리 기록</recom_title>
    <recom_author>이영희</recom_author>
    <recom_publisher>추리출판</recom_publisher>
    <recom_callno>813.8-이64ㅂ</recom_callno>
    <recom_contents>치밀한 추리소설 추천작입니다.</recom_contents>
    <publish_year>2022</publish_year>
    <recome_isbn>9791199999999</recome_isbn>
  </list>
</root>
""".encode("utf-8")

        def fake_urlopen(request, timeout=8.0):
            return _FakeResponse(xml_bytes)

        client = NationalLibraryClient(api_key="dummy-key", urlopen_fn=fake_urlopen)
        result = client.fetch_for_leaf("mystery", api_mode="saseo", rng=random.Random(1))
        self.assertEqual(result.source, "nl_saseo_api")
        self.assertEqual(len(result.books), 1)
        self.assertEqual(result.books[0].title, "별빛 추리 기록")
        self.assertEqual(result.books[0].isbn, "9791199999999")


class _InMemorySocket:
    """Minimal socket adapter for testing BaseHTTPRequestHandler without TCP ports."""

    def __init__(self, raw_request: bytes) -> None:
        self._rfile = io.BytesIO(raw_request)
        self._wfile = io.BytesIO()

    def makefile(self, mode: str, *args, **kwargs):
        return self._rfile if "r" in mode else self._wfile

    def sendall(self, data: bytes) -> None:
        self._wfile.write(data)

    def close(self) -> None:
        return None


class WebApiIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.storage = ReadingLogStorage(data_dir=Path(self.tmp_dir.name))
        self.recommender = BookRecommender(storage=self.storage, rng=random.Random(7))
        self.handler_cls = make_handler(self.storage, self.recommender)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def _dispatch(self, method: str, path: str, body: dict | None = None) -> tuple[int, str]:
        payload = json.dumps(body).encode("utf-8") if body is not None else b""
        headers = (
            f"{method} {path} HTTP/1.1\r\n"
            "Host: localhost\r\n"
            f"Content-Length: {len(payload)}\r\n"
            "Content-Type: application/json\r\n\r\n"
        ).encode("utf-8")
        sock = _InMemorySocket(headers + payload)
        self.handler_cls(sock, ("127.0.0.1", 0), None)
        raw_resp = sock._wfile.getvalue().decode("utf-8")
        head, _, resp_body = raw_resp.partition("\r\n\r\n")
        status_code = int(head.splitlines()[0].split()[1])
        return status_code, resp_body

    def _request_json(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        status, resp_body = self._dispatch(method, path, body)
        return status, json.loads(resp_body)

    def test_end_to_end_http_flow(self) -> None:
        status, html = self._dispatch("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("조건별 랜덤 책 추천기", html)
        self.assertIn('id="themeToggleBtn"', html)

        status, genres_data = self._request_json("GET", "/api/genres")
        self.assertEqual(status, 200)
        self.assertEqual([r["name"] for r in genres_data["roots"]], ["문학", "비문학"])

        status, rec_data = self._request_json("POST", "/api/recommend", {"genre_id": "nonfiction"})
        self.assertEqual(status, 200)
        entry_id = rec_data["log_entry"]["id"]

        status, read_data = self._request_json(
            "POST",
            f"/api/logs/{entry_id}/read",
            {"review": "생각할 거리가 많은 책이었습니다."},
        )
        self.assertEqual(status, 200)
        self.assertTrue(read_data["entry"]["is_read"])
        self.assertEqual(read_data["entry"]["review"], "생각할 거리가 많은 책이었습니다.")

        status, logs_data = self._request_json("GET", "/api/logs")
        self.assertEqual(status, 200)
        self.assertEqual(len(logs_data["entries"]), 1)
        self.assertTrue(logs_data["entries"][0]["is_read"])


if __name__ == "__main__":
    unittest.main()
