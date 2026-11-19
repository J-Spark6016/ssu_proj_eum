"""습득물 조회 인터페이스와 MySQL을 설정하지 않은 개발 환경의 샘플 데이터."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))


@dataclass
class FoundItem:
    id: int
    title: str        # 물품명
    category: str     # 종류
    status: str       # 보관 상태
    place_name: str   # 보관 장소
    lat: float
    lng: float
    found_at: datetime  # 습득 일시
    province: str = ""
    district: str = ""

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
            "lat": self.lat,
            "lng": self.lng,
            "foundAt": self.found_at.isoformat(timespec="minutes"),
            "foundAtMs": self.found_at_ms,
            "province": self.province,
            "district": self.district,
        }


class FoundItemRepository(ABC):
    @abstractmethod
    def list_in_bbox(self, min_lat: float, max_lat: float, min_lng: float, max_lng: float) -> list[FoundItem]:
        """사각형 범위 안의 습득물. 정확한 거리 계산은 호출한 쪽(match_service)이 합니다."""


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


class MemoryFoundItemRepository(FoundItemRepository):
    def __init__(self, items: list[FoundItem] | None = None) -> None:
        self._items = list(items if items is not None else [])

    def list_in_bbox(self, min_lat, max_lat, min_lng, max_lng) -> list[FoundItem]:
        return [i for i in self._items if min_lat <= i.lat <= max_lat and min_lng <= i.lng <= max_lng]
