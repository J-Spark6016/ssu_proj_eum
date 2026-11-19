"""분실물·습득물 사진 저장소.

사진은 브라우저에서 줄여(긴 변 1280px JPEG) 보낸 것을 DB(item_photos)에 그대로 저장합니다.
배포 서버의 디스크는 다시 배포하면 지워질 수 있어서 파일 대신 DB에 둡니다.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

ITEM_TYPES = ("found", "lost")


@dataclass
class Photo:
    content_type: str  # image/jpeg 또는 image/png
    data: bytes


class ItemPhotoRepository(ABC):
    @abstractmethod
    def get(self, photo_id: int) -> Photo | None:
        """사진 하나. 없으면 None."""


class MemoryItemPhotoRepository(ItemPhotoRepository):
    """메모리 저장소. 메모리 습득물·분실물 저장소가 함께 씁니다."""

    def __init__(self) -> None:
        self._photos: dict[int, tuple[str, int, int, Photo]] = {}  # id → (종류, 물건 id, 순서, 사진)
        self._next_id = 1

    def add(self, item_type: str, item_id: int, photos: list[Photo]) -> list[int]:
        ids = []
        for position, photo in enumerate(photos):
            self._photos[self._next_id] = (item_type, item_id, position, photo)
            ids.append(self._next_id)
            self._next_id += 1
        return ids

    def first_photo_id(self, item_type: str, item_id: int) -> int | None:
        found = [(pos, pid) for pid, (t, iid, pos, _p) in self._photos.items() if t == item_type and iid == item_id]
        return min(found)[1] if found else None

    def get(self, photo_id: int) -> Photo | None:
        entry = self._photos.get(photo_id)
        return entry[3] if entry else None


def photo_url(photo_id: int | None) -> str | None:
    return f"/api/items/photos/{photo_id}" if photo_id else None
