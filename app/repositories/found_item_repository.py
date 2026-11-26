"""분실·습득물 조회 인터페이스와 개발 환경의 샘플 데이터."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))


@dataclass
class FoundItem:
    id: int
    title: str        # 물품명
    category: str     # 종류
    status: str       # 보관 상태
    place_name: str   # 보관 장소
    lat: float | None
    lng: float | None
    found_at: datetime  # 분실·습득 일시
    province: str = ""  # 시·도 (예: 서울특별시)
    district: str = ""  # 시·군·구 (예: 동작구)
    report_type: str = "found"
    photo_url: str | None = None
    location_detail: str | None = None
    description: str = ""

    @property
    def found_at_ms(self) -> int:
        return int(self.found_at.timestamp() * 1000)

    def to_public_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "category": self.category,
            "status": self.status,
            "placeName": self.place_name,
            "province": self.province,
            "district": self.district,
            "lat": self.lat,
            "lng": self.lng,
            "foundAt": self.found_at.isoformat(timespec="minutes"),
            "foundAtMs": self.found_at_ms,
            "photoUrl": self.photo_url,
        }


class FoundItemRepository(ABC):
    @abstractmethod
    def list_in_bbox(self, min_lat: float, max_lat: float, min_lng: float, max_lng: float) -> list[FoundItem]:
        """사각형 범위 안의 습득물. 정확한 거리 계산은 호출한 쪽(match_service)이 합니다."""

    @abstractmethod
    def search(self, filters: "ItemFilters") -> list[FoundItem]:
        """조건에 맞는 분실·습득물을 발생일 최신순으로 돌려줍니다."""

    @abstractmethod
    def regions(self) -> list[tuple[str, str]]:
        """목록 필터에 쓰는 등록 물품의 (시·도, 시·군·구) 조합."""

    @abstractmethod
    def public_detail(self, item_id: int) -> dict | None:
        """공개 가능한 물품 정보만 반환합니다."""


@dataclass
class ItemFilters:
    """목록 검색 조건. 빈 값(None, "")은 조건 없음입니다. 날짜는 양 끝을 포함합니다."""
    province: str = ""
    district: str = ""
    category: str = ""
    start: date | None = None
    end: date | None = None
    limit: int = 200
    report_type: str = ""
    terms: tuple[str, ...] = ()
    bounds: tuple[float, float, float, float] | None = None
    active_only: bool = False
    sort: str = "latest"

    def matches(self, item: FoundItem) -> bool:
        day = item.found_at.astimezone(KST).date()
        searchable = " ".join(filter(None, (item.title, item.category, item.place_name, item.location_detail,
                                             item.province, item.district, item.description))).casefold()
        return (
            (not self.province or item.province == self.province)
            and (not self.district or item.district == self.district)
            and (not self.category or item.category == self.category)
            and (not self.report_type or item.report_type == self.report_type)
            and (self.start is None or day >= self.start)
            and (self.end is None or day <= self.end)
            and all(term.casefold() in searchable for term in self.terms)
            and (self.bounds is None or self._in_bounds(item))
            and (not self.active_only or item.status not in {"resolved", "반환완료", "찾기완료"})
        )

    def _in_bounds(self, item: FoundItem) -> bool:
        south, north, west, east = self.bounds
        if item.lat is None or item.lng is None or not south <= item.lat <= north:
            return False
        return west <= item.lng <= east if west <= east else item.lng >= west or item.lng <= east


def _t(month: int, day: int, hour: int, minute: int) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=KST)


# 샘플 경로(tests/sample-timeline.json)의 동선 주변에 둔 가짜 습득물. 일부는 일부러 경로에서 멀거나 시간이 맞지 않습니다.
SAMPLE_ITEMS = [
    FoundItem(1, "검정 가죽 지갑", "지갑", "보관중", "노량진역 1번 출구 안내센터", 37.5131, 126.9430, _t(11, 10, 15, 10)),
    FoundItem(2, "에어팟 프로 케이스", "이어폰", "보관중", "숭실대입구역 역무실", 37.4968, 126.9533, _t(11, 11, 11, 30)),
    FoundItem(3, "파란색 장우산", "우산", "보관중", "흑석역 역무실", 37.5090, 126.9632, _t(11, 12, 14, 0)),
    FoundItem(4, "갤럭시 휴대폰 (검정 케이스)", "휴대폰", "경찰서 인계", "사당파출소", 37.4770, 126.9810, _t(11, 10, 18, 20)),
    FoundItem(5, "회색 백팩", "가방", "보관중", "노들나루공원 관리사무소", 37.5180, 126.9510, _t(11, 11, 17, 0)),
    FoundItem(6, "학생증이 든 카드지갑", "지갑", "보관중", "상도1동 주민센터", 37.5025, 126.9490, _t(11, 11, 13, 40)),
    # 아래는 매칭에서 제외되는 것을 확인하기 위한 항목
    FoundItem(7, "검은 뿔테 안경", "기타", "보관중", "강남역 분실물센터", 37.4979, 127.0276, _t(11, 11, 12, 0)),
    FoundItem(8, "노트북 파우치", "가방", "보관중", "홍대입구역 고객센터", 37.5572, 126.9245, _t(11, 12, 16, 0)),
    FoundItem(9, "하늘색 텀블러", "기타", "보관중", "노량진역 2번 출구", 37.5136, 126.9420, _t(11, 9, 8, 0)),   # 경로보다 먼저 습득됨
    FoundItem(10, "열쇠 꾸러미", "기타", "보관중", "노량진 수산시장 안내소", 37.5112, 126.9370, _t(11, 12, 10, 0)),  # 반경을 넓혀야 보임
]


# 샘플 습득물의 지역 (id → 시·군·구). 모두 서울특별시입니다.
_SAMPLE_DISTRICTS = {1: "동작구", 2: "동작구", 3: "동작구", 4: "동작구", 5: "동작구",
                     6: "동작구", 7: "강남구", 8: "마포구", 9: "동작구", 10: "동작구"}
for _item in SAMPLE_ITEMS:
    _item.province, _item.district = "서울특별시", _SAMPLE_DISTRICTS[_item.id]


class MemoryFoundItemRepository(FoundItemRepository):
    def __init__(self, items: list[FoundItem] | None = None) -> None:
        self._items = list(items if items is not None else [])

    def list_in_bbox(self, min_lat, max_lat, min_lng, max_lng) -> list[FoundItem]:
        return [i for i in self._items
                if i.report_type == "found" and i.status not in {"resolved", "반환완료"}
                and i.lat is not None and i.lng is not None
                and min_lat <= i.lat <= max_lat and min_lng <= i.lng <= max_lng]

    def search(self, filters: ItemFilters) -> list[FoundItem]:
        found = [i for i in self._items if filters.matches(i)]
        if filters.sort == "name":
            found.sort(key=lambda item: (item.title.casefold(), item.id))
        else:
            found.sort(key=lambda item: (item.found_at, item.id), reverse=filters.sort == "latest")
        return found[: filters.limit]

    def regions(self) -> list[tuple[str, str]]:
        return sorted({(i.province, i.district) for i in self._items if i.province})

    def public_detail(self, item_id: int) -> dict | None:
        item = next((item for item in self._items if item.id == item_id), None)
        if item is None:
            return None
        return {**item.to_public_dict(), "type": item.report_type, "photoUrls": []}
