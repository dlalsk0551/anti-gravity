"""Interactive CLI interface for the hierarchical book recommender."""

from __future__ import annotations

from book_recommender.genres import GENRE_TREE, ROOT_GENRE_IDS, get_genre
from book_recommender.recommender import BookRecommender, NoAvailableBooksError, resolve_api_key
from book_recommender.storage import ReadingLogStorage


def _choose_genre_interactive() -> str | None:
    """Walk the user through 1-3 levels of genre selection, allowing parent-level random pick."""
    print("\n=== 1단계: 대분류 선택 ===")
    for idx, gid in enumerate(ROOT_GENRE_IDS, start=1):
        print(f"  {idx}. {GENRE_TREE[gid].name}")
    print("  0. 이전 메뉴로 돌아가기")

    choice = input("번호를 선택하세요: ").strip()
    if choice == "0" or not choice:
        return None
    if choice not in {"1", "2"}:
        print("올바른 번호를 입력해 주세요.")
        return None

    selected_id = ROOT_GENRE_IDS[int(choice) - 1]
    while True:
        node = get_genre(selected_id)
        if node.is_leaf:
            return selected_id

        print(f"\n=== '{node.name}' 하위 장르 선택 ===")
        print(f"  0. [{node.name}] 전체에서 바로 랜덤 추천받기")
        for idx, child_id in enumerate(node.children, start=1):
            child = get_genre(child_id)
            suffix = " (세부 장르 있음)" if not child.is_leaf else ""
            print(f"  {idx}. {child.name}{suffix}")

        sub_choice = input("번호를 선택하세요: ").strip()
        if sub_choice == "0" or sub_choice == "":
            return selected_id
        if sub_choice.isdigit() and 1 <= int(sub_choice) <= len(node.children):
            selected_id = node.children[int(sub_choice) - 1]
        else:
            print("올바른 번호를 입력해 주세요.")


def _show_logs_and_mark_read(storage: ReadingLogStorage) -> None:
    entries = storage.load_entries()
    if not entries:
        print("\n아직 추천 로그가 없습니다.")
        return

    print("\n=== 추천 및 독서 로그 ===")
    for idx, entry in enumerate(entries, start=1):
        status = "완독" if entry.is_read else "미독"
        path_str = " > ".join(entry.matched_genre_path)
        print(
            f"  {idx}. [{status}] {entry.title} - {entry.author} "
            f"({path_str} | {entry.recommended_at})"
        )
        if entry.review:
            print(f"     감상평: {entry.review}")

    target = input("\n완독 표시 및 감상평을 남길 번호 (취소: Enter): ").strip()
    if not target:
        return
    if not target.isdigit() or not (1 <= int(target) <= len(entries)):
        print("올바른 번호가 아닙니다.")
        return

    entry = entries[int(target) - 1]
    review = input(f"'{entry.title}'에 대한 짧은 감상평을 입력하세요: ").strip()
    updated = storage.mark_as_read(entry.id, review=review)
    print(f"'{updated.title}'을(를) 완독 처리했습니다. 다음 추천부터 제외됩니다.")


def _configure_api(storage: ReadingLogStorage) -> None:
    current_key, current_mode = resolve_api_key(storage)
    print(f"\n현재 API 모드: {current_mode}, API 키 설정 여부: {'예' if current_key else '아니오'}")
    new_key = input("국립중앙도서관 Open API 키 (유지하려면 Enter, 삭제하려면 'clear'): ").strip()
    if new_key.lower() == "clear":
        key_to_save = ""
    elif not new_key:
        key_to_save = current_key
    else:
        key_to_save = new_key

    print("API 모드 선택: 1) auto(자동)  2) search(소장자료 검색)  3) saseo(사서추천도서)  4) sample(샘플)")
    mode_choice = input(f"번호 입력 (현재 {current_mode}, 유지하려면 Enter): ").strip()
    mode_map = {"1": "auto", "2": "search", "3": "saseo", "4": "sample"}
    mode_to_save = mode_map.get(mode_choice, current_mode)
    storage.save_config(nl_api_key=key_to_save, api_mode=mode_to_save)
    print("설정이 저장되었습니다.")


def run_cli() -> None:
    """Run interactive terminal loop."""
    storage = ReadingLogStorage()
    recommender = BookRecommender(storage=storage)

    print("=========================================")
    print("  국립중앙도서관 연동 맞춤형 책 추천기")
    print("=========================================")

    while True:
        print("\n[메뉴]")
        print("  1. 조건 선택 후 랜덤 책 추천받기")
        print("  2. 추천 로그 보기 / 완독 & 감상평 남기기")
        print("  3. 국립중앙도서관 Open API 설정")
        print("  0. 종료")

        menu = input("선택: ").strip()
        if menu == "0":
            print("프로그램을 종료합니다.")
            break
        elif menu == "1":
            genre_id = _choose_genre_interactive()
            if not genre_id:
                continue
            try:
                outcome = recommender.recommend(genre_id)
            except NoAvailableBooksError as exc:
                print(f"\n[안내] {exc}")
                continue
            book = outcome.book
            print("\n-----------------------------------------")
            print(f"선택 조건: {' > '.join(outcome.log_entry.selected_genre_path)}")
            print(f"추천 도서: {book.title}")
            print(f"저자/출판: {book.author} | {book.publisher} ({book.publish_year or '연도미상'})")
            print(f"세부 장르: {' > '.join(book.genre_path)}")
            if book.isbn:
                print(f"ISBN: {book.isbn}")
            if book.description:
                print(f"소개: {book.description}")
            if outcome.fallback_reason:
                print(f"참고: {outcome.fallback_reason}")
            print("-> 추천 로그에 자동 저장되었습니다.")
            print("-----------------------------------------")
        elif menu == "2":
            _show_logs_and_mark_read(storage)
        elif menu == "3":
            _configure_api(storage)
        else:
            print("메뉴 번호를 다시 확인해 주세요.")
