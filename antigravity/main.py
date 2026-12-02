"""Entry point for the hierarchical book recommender application."""

from __future__ import annotations

import argparse

from book_recommender.cli import run_cli
from book_recommender.web import run_web_server


def main() -> None:
    parser = argparse.ArgumentParser(
        description="국립중앙도서관 Open API 기반 장르 계층형 책 추천 프로그램"
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="웹 서버 대신 터미널 대화형(CLI) 모드로 실행합니다.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="웹 서버 호스트 (기본: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="웹 서버 포트 (기본: 8000)")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="웹 서버 실행 시 브라우저를 자동으로 열지 않습니다.",
    )
    args = parser.parse_args()

    if args.cli:
        run_cli()
    else:
        run_web_server(
            host=args.host,
            port=args.port,
            open_browser=not args.no_browser,
        )


if __name__ == "__main__":
    main()
