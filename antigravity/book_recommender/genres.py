"""Genre taxonomy and National Library of Korea Open API query mappings."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GenreNode:
    """Represents a node in the book genre hierarchy."""

    id: str
    name: str
    parent_id: str | None
    keywords: tuple[str, ...]
    kdc_prefixes: tuple[str, ...]
    saseo_dr_code: str | None
    children: tuple[str, ...] = ()

    @property
    def is_leaf(self) -> bool:
        return len(self.children) == 0


GENRE_TREE: dict[str, GenreNode] = {
    # 1단계: 대분류
    "literature": GenreNode(
        id="literature",
        name="문학",
        parent_id=None,
        keywords=("문학",),
        kdc_prefixes=("8",),
        saseo_dr_code="11",
        children=("novel", "poetry", "essay", "drama"),
    ),
    "nonfiction": GenreNode(
        id="nonfiction",
        name="비문학",
        parent_id=None,
        keywords=("인문", "교양"),
        kdc_prefixes=("0", "1", "2", "3", "4", "5", "6", "7", "9"),
        saseo_dr_code="6",
        children=("history_nf", "philosophy", "science", "economy", "humanities"),
    ),
    # 2단계: 문학 하위
    "novel": GenreNode(
        id="novel",
        name="소설",
        parent_id="literature",
        keywords=("소설", "장편소설"),
        kdc_prefixes=("813", "823", "833", "843", "853", "863", "873", "883", "893", "808.3", "8"),
        saseo_dr_code="11",
        children=("mystery", "sf", "romance", "fantasy", "history_novel"),
    ),
    "poetry": GenreNode(
        id="poetry",
        name="시",
        parent_id="literature",
        keywords=("시집", "현대시", "시선집"),
        kdc_prefixes=("811", "821", "831", "841", "851", "861", "871", "881", "891", "808.1", "8"),
        saseo_dr_code="11",
    ),
    "essay": GenreNode(
        id="essay",
        name="에세이",
        parent_id="literature",
        keywords=("에세이", "산문집", "수필"),
        kdc_prefixes=("814", "818", "824", "834", "844", "854", "864", "874", "884", "894", "8"),
        saseo_dr_code="11",
    ),
    "drama": GenreNode(
        id="drama",
        name="희곡",
        parent_id="literature",
        keywords=("희곡", "희곡집", "연극 대본"),
        kdc_prefixes=("812", "822", "832", "842", "852", "862", "872", "882", "892", "808.2", "8"),
        saseo_dr_code="11",
    ),
    # 3단계: 소설 하위
    "mystery": GenreNode(
        id="mystery",
        name="추리",
        parent_id="novel",
        keywords=("추리소설", "미스터리 소설", "탐정소설"),
        kdc_prefixes=("813", "823", "833", "843", "853", "863", "873", "883", "893", "8"),
        saseo_dr_code="11",
    ),
    "sf": GenreNode(
        id="sf",
        name="SF",
        parent_id="novel",
        keywords=("SF소설", "과학소설", "SF 장편소설"),
        kdc_prefixes=("813", "823", "833", "843", "853", "863", "873", "883", "893", "8"),
        saseo_dr_code="11",
    ),
    "romance": GenreNode(
        id="romance",
        name="로맨스",
        parent_id="novel",
        keywords=("로맨스 소설", "연애소설"),
        kdc_prefixes=("813", "823", "833", "843", "853", "863", "873", "883", "893", "8"),
        saseo_dr_code="11",
    ),
    "fantasy": GenreNode(
        id="fantasy",
        name="판타지",
        parent_id="novel",
        keywords=("판타지 소설", "판타지 장편소설"),
        kdc_prefixes=("813", "823", "833", "843", "853", "863", "873", "883", "893", "8"),
        saseo_dr_code="11",
    ),
    "history_novel": GenreNode(
        id="history_novel",
        name="역사",
        parent_id="novel",
        keywords=("역사소설", "대하소설"),
        kdc_prefixes=("813", "823", "833", "843", "853", "863", "873", "883", "893", "8"),
        saseo_dr_code="11",
    ),
    # 2단계: 비문학 하위
    "history_nf": GenreNode(
        id="history_nf",
        name="역사",
        parent_id="nonfiction",
        keywords=("역사", "세계사", "한국사"),
        kdc_prefixes=("9",),
        saseo_dr_code="6",
    ),
    "philosophy": GenreNode(
        id="philosophy",
        name="철학",
        parent_id="nonfiction",
        keywords=("철학", "사상", "윤리학"),
        kdc_prefixes=("1",),
        saseo_dr_code="6",
    ),
    "science": GenreNode(
        id="science",
        name="과학",
        parent_id="nonfiction",
        keywords=("과학", "자연과학", "물리학", "생물학"),
        kdc_prefixes=("4", "5"),
        saseo_dr_code="4",
    ),
    "economy": GenreNode(
        id="economy",
        name="경제경영",
        parent_id="nonfiction",
        keywords=("경제", "경영", "경제학", "마케팅"),
        kdc_prefixes=("32", "33"),
        saseo_dr_code="5",
    ),
    "humanities": GenreNode(
        id="humanities",
        name="인문사회",
        parent_id="nonfiction",
        keywords=("인문학", "사회학", "사회과학"),
        kdc_prefixes=("30", "31", "33", "34", "35", "36", "37", "38", "39", "0", "1", "3"),
        saseo_dr_code="5",
    ),
}

ROOT_GENRE_IDS: tuple[str, ...] = ("literature", "nonfiction")


def get_genre(genre_id: str) -> GenreNode:
    """Return a GenreNode by ID or raise ValueError."""
    if genre_id not in GENRE_TREE:
        raise ValueError(f"알 수 없는 장르 ID입니다: {genre_id}")
    return GENRE_TREE[genre_id]


def get_leaf_genre_ids(genre_id: str) -> list[str]:
    """Return all leaf genre IDs under the given genre node (inclusive if leaf)."""
    node = get_genre(genre_id)
    if node.is_leaf:
        return [node.id]
    leaves: list[str] = []
    for child_id in node.children:
        leaves.extend(get_leaf_genre_ids(child_id))
    return leaves


def get_genre_path(genre_id: str) -> list[str]:
    """Return human-readable breadcrumb path from root to the given genre."""
    path: list[str] = []
    current_id: str | None = genre_id
    while current_id is not None:
        node = get_genre(current_id)
        path.append(node.name)
        current_id = node.parent_id
    path.reverse()
    return path


def serialize_genre_tree() -> dict:
    """Return a JSON-serializable structure of the genre hierarchy for clients."""
    def build_node(gid: str) -> dict:
        node = GENRE_TREE[gid]
        return {
            "id": node.id,
            "name": node.name,
            "parent_id": node.parent_id,
            "is_leaf": node.is_leaf,
            "path": get_genre_path(gid),
            "children": [build_node(cid) for cid in node.children],
        }

    return {"roots": [build_node(rid) for rid in ROOT_GENRE_IDS]}
