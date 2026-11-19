"""분실물 저장소 인터페이스와 메모리 구현. MySQL 구현은 mysql_lost_item_repository.py에 있습니다."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from .found_item_repository import ItemFilters
from .item_photo_repository import MemoryItemPhotoRepository, Photo, photo_url

LOST_STATUS = "찾는 중"  # 새로 등록한 분실물의 상태


@dataclass
class LostItem:
    id: int
    title: str
    category: str
    description: str
    lost_at: datetime   # 분실 일시 (KST)
    has_time: bool      # False면 분실 시간을 모름
    province: str
    district: str
    place_name: str     # 분실 상세 장소 (빈 값 가능)
    status: str = LOST_STATUS
    lat: float | None = None
    lng: float | None = None
    photo_id: int | None = None

    @property
    def occurred_at(self) -> datetime:
        return self.lost_at

    def to_public_dict(self) -> dict:
        return {
            "id": self.id,
            "type": "lost",
            "title": self.title,
            "category": self.category,
            "status": self.status,
            "placeName": self.place_name,
            "province": self.province,
            "district": self.district,
            "lat": self.lat,
            "lng": self.lng,
            "lostAt": self.lost_at.isoformat(timespec="minutes"),
            "lostAtMs": int(self.lost_at.timestamp() * 1000),
            "hasTime": self.has_time,
            "photoUrl": photo_url(self.photo_id),
        }


@dataclass
class NewLostItem:
    """등록 화면에서 받은 분실물. 연락처는 공개하지 않습니다."""
    title: str
    category: str
    description: str
    lost_at: datetime
    has_time: bool
    province: str
    district: str
    lost_place: str
    contact_name: str
    contact_phone: str
    contact_email: str
    lat: float | None = None
    lng: float | None = None
    user_id: int | None = None


class LostItemRepository(ABC):
    @abstractmethod
    def create(self, new: NewLostItem, photos: list[Photo]) -> LostItem:
        """분실물과 사진을 함께 저장합니다."""

    @abstractmethod
    def search(self, filters: ItemFilters) -> list[LostItem]:
        """목록 화면용 검색. 분실일 최신순."""

    @abstractmethod
    def regions(self) -> list[tuple[str, str]]:
        """등록된 분실물에 있는 (시·도, 시·군·구) 조합."""


class MemoryLostItemRepository(LostItemRepository):
    def __init__(self, photos: MemoryItemPhotoRepository | None = None) -> None:
        self._items: list[LostItem] = []
        self._photos = photos or MemoryItemPhotoRepository()
        self.contacts: dict[int, tuple] = {}  # 테스트 확인용: id → (이름, 전화, 이메일, 회원 id)

    def create(self, new: NewLostItem, photos: list[Photo]) -> LostItem:
        item_id = len(self._items) + 1
        photo_ids = self._photos.add("lost", item_id, photos)
        item = LostItem(
            id=item_id, title=new.title, category=new.category, description=new.description,
            lost_at=new.lost_at, has_time=new.has_time, province=new.province, district=new.district,
            place_name=new.lost_place, lat=new.lat, lng=new.lng, photo_id=photo_ids[0] if photo_ids else None,
        )
        self._items.append(item)
        self.contacts[item_id] = (new.contact_name, new.contact_phone, new.contact_email, new.user_id)
        return item

    def search(self, filters: ItemFilters) -> list[LostItem]:
        found = [i for i in self._items if filters.matches(i)]
        found.sort(key=lambda i: (i.lost_at, i.id), reverse=True)
        return found[: filters.limit]

    def regions(self) -> list[tuple[str, str]]:
        return sorted({(i.province, i.district) for i in self._items if i.province})
