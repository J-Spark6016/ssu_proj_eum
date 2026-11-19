"""습득물 저장소 인터페이스, 메모리 구현과 샘플 데이터.

MySQL 구현은 mysql_found_item_repository.py에 있습니다. (DB_HOST 등을 설정하면 그쪽을 씁니다)
SAMPLE_ITEMS는 DB 없이 화면·매칭을 확인하기 위한 가짜 데이터입니다.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from .item_photo_repository import MemoryItemPhotoRepository, Photo, photo_url

KST = timezone(timedelta(hours=9))


@dataclass
class FoundItem:
    id: int
    title: str        # 물품명
    category: str     # 종류
    status: str       # 보관 상태
    place_name: str   # 보관 장소
    lat: float | None   # 습득 위치. 등록 시 주소를 좌표로 바꾸지 못했으면 None (지도·경로 매칭에서 빠짐)
    lng: float | None
    found_at: datetime  # 습득 일시
    province: str = ""  # 시·도 (예: 서울특별시)
    district: str = ""  # 시·군·구 (예: 동작구)
    has_time: bool = True     # False면 습득 시간을 몰라 found_at의 시각(00:00)은 의미 없음
    found_place: str = ""     # 습득한 상세 장소 (보관 장소와 다를 수 있음)
    description: str = ""     # 물건의 특징
    photo_id: int | None = None  # 대표 사진

    @property
    def found_at_ms(self) -> int:
        return int(self.found_at.timestamp() * 1000)

    @property
    def occurred_at(self) -> datetime:
        return self.found_at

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
            "hasTime": self.has_time,
            "foundPlace": self.found_place,
            "photoUrl": photo_url(self.photo_id),
        }


@dataclass
class NewFoundItem:
    """등록 화면에서 받은 습득물. 연락처는 저장만 하고 공개 API로는 내보내지 않습니다."""
    title: str
    category: str
    description: str
    found_at: datetime
    has_time: bool
    province: str
    district: str
    found_place: str
    custody: str          # self 직접 보관 / institution 기관에 맡김
    storage_place: str    # 현재 보관 장소 → found_items.place_name
    contact_name: str
    contact_phone: str
    contact_email: str
    contact_public: bool
    lat: float | None = None
    lng: float | None = None
    user_id: int | None = None

    @property
    def status(self) -> str:
        return "기관 보관" if self.custody == "institution" else "보관중"


class FoundItemRepository(ABC):
    @abstractmethod
    def list_in_bbox(self, min_lat: float, max_lat: float, min_lng: float, max_lng: float) -> list[FoundItem]:
        """사각형 범위 안의 습득물. 정확한 거리 계산은 호출한 쪽(match_service)이 합니다."""

    @abstractmethod
    def search(self, filters: "ItemFilters") -> list[FoundItem]:
        """목록 화면용 검색. 조건에 맞는 습득물을 습득일 최신순으로 돌려줍니다."""

    @abstractmethod
    def regions(self) -> list[tuple[str, str]]:
        """등록된 습득물에 있는 (시·도, 시·군·구) 조합. 필터 선택지를 채우는 데 씁니다."""

    @abstractmethod
    def create(self, new: NewFoundItem, photos: list[Photo]) -> FoundItem:
        """습득물과 사진을 함께 저장하고 저장된 습득물을 돌려줍니다."""


@dataclass
class ItemFilters:
    """목록 검색 조건. 빈 값(None, "")은 조건 없음입니다. 날짜는 양 끝을 포함합니다."""
    province: str = ""
    district: str = ""
    category: str = ""
    start: date | None = None
    end: date | None = None
    keyword: str = ""  # 띄어쓰기로 나눈 단어가 모두 물품명·분류·보관 장소 중 어딘가에 있어야 함
    limit: int = 200

    @property
    def words(self) -> list[str]:
        return self.keyword.split()[:5]

    def matches(self, item) -> bool:
        """item: FoundItem 또는 LostItem (occurred_at = 습득·분실 일시)"""
        day = item.occurred_at.astimezone(KST).date()
        text = f"{item.title} {item.category} {item.place_name}".lower()
        return (
            all(word.lower() in text for word in self.words) and
            (not self.province or item.province == self.province)
            and (not self.district or item.district == self.district)
            and (not self.category or item.category == self.category)
            and (self.start is None or day >= self.start)
            and (self.end is None or day <= self.end)
        )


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
    def __init__(self, items: list[FoundItem] | None = None, photos: MemoryItemPhotoRepository | None = None) -> None:
        self._items = list(items if items is not None else [])
        self._photos = photos or MemoryItemPhotoRepository()
        self._next_id = max((i.id for i in self._items), default=0) + 1
        # 테스트 확인용: id → (이름, 전화, 이메일, 공개 여부, 등록한 회원 id)
        self.contacts: dict[int, tuple] = {}

    def list_in_bbox(self, min_lat, max_lat, min_lng, max_lng) -> list[FoundItem]:
        return [i for i in self._items if i.lat is not None and i.lng is not None
                and min_lat <= i.lat <= max_lat and min_lng <= i.lng <= max_lng]

    def create(self, new: NewFoundItem, photos: list[Photo]) -> FoundItem:
        item_id, self._next_id = self._next_id, self._next_id + 1
        photo_ids = self._photos.add("found", item_id, photos)
        item = FoundItem(
            id=item_id, title=new.title, category=new.category, status=new.status,
            place_name=new.storage_place, lat=new.lat, lng=new.lng, found_at=new.found_at,
            province=new.province, district=new.district, has_time=new.has_time,
            found_place=new.found_place, description=new.description,
            photo_id=photo_ids[0] if photo_ids else None,
        )
        self._items.append(item)
        self.contacts[item_id] = (new.contact_name, new.contact_phone, new.contact_email, new.contact_public, new.user_id)
        return item

    def search(self, filters: ItemFilters) -> list[FoundItem]:
        found = [i for i in self._items if filters.matches(i)]
        found.sort(key=lambda i: (i.found_at, i.id), reverse=True)
        return found[: filters.limit]

    def regions(self) -> list[tuple[str, str]]:
        return sorted({(i.province, i.district) for i in self._items if i.province})
