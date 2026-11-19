"""분실물·습득물 등록 화면의 입력값 검증.

화면(items/register.html, register-lost.html)의 input name을 그대로 받습니다.
잘못된 값은 RegistrationError(field, message)로 알려 주며, field는 화면의 input id와 같아서
화면은 #<field>-error 문구 자리에 message를 보여 줍니다.
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime, time

from ..repositories.found_item_repository import KST, NewFoundItem
from ..repositories.item_photo_repository import Photo
from ..repositories.lost_item_repository import NewLostItem

CATEGORIES = ["지갑", "휴대폰", "이어폰", "가방", "우산", "의류", "기타"]
PROVINCES = [
    "서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시", "울산광역시",
    "세종특별자치시", "경기도", "강원특별자치도", "충청북도", "충청남도", "전북특별자치도", "전라남도",
    "경상북도", "경상남도", "제주특별자치도",
]
MAX_PHOTOS = 5
MAX_PHOTO_BYTES = 2 * 1024 * 1024  # 브라우저에서 줄인 뒤 기준 (원본은 10MB까지 고를 수 있음)
_SIGNATURES = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG\r\n\x1a\n": "image/png"}
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE = re.compile(r"^01[016789]\d{7,8}$")  # 휴대전화 번호 (하이픈·공백 제거 후)


def _josa(word: str, with_final: str, without_final: str) -> str:
    """받침 유무에 맞는 조사를 붙입니다. 예: 물품명을, 시·군·구를"""
    last = word[-1]
    has_final = "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 != 0
    return word + (with_final if has_final else without_final)


class RegistrationError(Exception):
    def __init__(self, field: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.field, self.message, self.status = field, message, status


class _Form:
    def __init__(self, form) -> None:
        self._form = form

    def text(self, name: str, label: str, max_length: int, required: bool = True) -> str:
        value = (self._form.get(name) or "").strip()
        if required and not value:
            raise RegistrationError(name, f"{_josa(label, '을', '를')} 입력해 주세요.")
        if len(value) > max_length:
            raise RegistrationError(name, f"{_josa(label, '은', '는')} {max_length:,}자 이하로 입력해 주세요.")
        return value

    def choice(self, name: str, label: str, options) -> str:
        value = (self._form.get(name) or "").strip()
        if value not in options:
            raise RegistrationError(name, f"{_josa(label, '을', '를')} 선택해 주세요.")
        return value

    def occurred_at(self, date_name: str, time_name: str, label: str) -> tuple[datetime, bool]:
        raw_date = (self._form.get(date_name) or "").strip()
        try:
            day = date.fromisoformat(raw_date)
        except ValueError:
            raise RegistrationError(date_name, f"{label} 일자를 선택해 주세요.") from None
        raw_time = (self._form.get(time_name) or "").strip()
        has_time = bool(raw_time)
        try:
            clock = time.fromisoformat(raw_time) if has_time else time.min
        except ValueError:
            raise RegistrationError(time_name, f"{label} 시간 형식이 올바르지 않아요.") from None
        moment = datetime.combine(day, clock.replace(second=0, microsecond=0), tzinfo=KST)
        now = datetime.now(KST)
        if day > now.date() or (has_time and moment > now):
            raise RegistrationError(date_name if not has_time or day > now.date() else time_name,
                                    f"{label} 일시는 미래일 수 없어요.")
        if day.year < 2000:
            raise RegistrationError(date_name, f"{label} 일자를 다시 확인해 주세요.")
        return moment, has_time

    def contact(self) -> tuple[str, str, str]:
        name = self.text("contact-name", "이름", 30)
        phone = re.sub(r"[\s-]", "", self._form.get("contact-phone") or "")
        if not _PHONE.match(phone):
            raise RegistrationError("contact-phone", "휴대전화 번호를 확인해 주세요. (예: 010-1234-5678)")
        email = self.text("contact-email", "이메일", 254, required=False)
        if email and not _EMAIL.match(email):
            raise RegistrationError("contact-email", "이메일 형식을 확인해 주세요.")
        if self._form.get("consent") not in ("on", "true", "1"):
            raise RegistrationError("consent", "개인정보 수집 및 이용에 동의해 주세요.")
        return name, phone, email

    def coordinates(self) -> tuple[float | None, float | None]:
        """브라우저가 주소를 좌표로 바꿔 보낸 값(lat, lng). 없거나 이상하면 둘 다 None."""
        try:
            lat, lng = float(self._form.get("lat", "")), float(self._form.get("lng", ""))
        except ValueError:
            return None, None
        if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
            return None, None
        return round(lat, 6), round(lng, 6)


def read_photos(files) -> list[Photo]:
    """request.files.getlist("photos")를 검사해 Photo 목록으로 바꿉니다."""
    uploads = [f for f in files if f and f.filename]
    if len(uploads) > MAX_PHOTOS:
        raise RegistrationError("photos", f"사진은 최대 {MAX_PHOTOS}장까지 올릴 수 있어요.")
    photos = []
    for upload in uploads:
        data = upload.read(MAX_PHOTO_BYTES + 1)
        if len(data) > MAX_PHOTO_BYTES:
            raise RegistrationError("photos", "사진 용량이 너무 커요. 다른 사진을 골라 주세요.")
        # 파일 이름·Content-Type은 바꿔 보낼 수 있으므로 실제 파일 앞부분으로 형식을 확인합니다.
        content_type = next((t for sig, t in _SIGNATURES.items() if data.startswith(sig)), None)
        if content_type is None:
            raise RegistrationError("photos", "JPG 또는 PNG 사진만 올릴 수 있어요.")
        photos.append(Photo(content_type, data))
    return photos


def parse_found(form, user_id: int | None) -> NewFoundItem:
    f = _Form(form)
    title = f.text("item-name", "물품명", 100)
    category = f.choice("category", "분류", CATEGORIES)
    description = f.text("description", "물건의 특징", 1000)
    found_at, has_time = f.occurred_at("found-date", "found-time", "발견")
    province = f.choice("province", "시·도", PROVINCES)
    district = f.text("district", "시·군·구", 20)
    found_place = f.text("found-place", "상세 장소", 100, required=False)
    custody = f.choice("custody", "보관 주체", ("self", "institution"))
    storage_place = f.text("storage-place", "현재 보관 장소", 100)
    name, phone, email = f.contact()
    visibility = f.choice("visibility", "연락처 공개 범위", ("private", "public"))
    lat, lng = f.coordinates()
    return NewFoundItem(
        title=title, category=category, description=description, found_at=found_at, has_time=has_time,
        province=province, district=district, found_place=found_place, custody=custody,
        storage_place=storage_place, contact_name=name, contact_phone=phone, contact_email=email,
        contact_public=visibility == "public", lat=lat, lng=lng, user_id=user_id,
    )


def parse_lost(form, user_id: int | None) -> NewLostItem:
    f = _Form(form)
    title = f.text("item-name", "물품명", 100)
    category = f.choice("category", "분류", CATEGORIES)
    description = f.text("description", "물건의 특징", 1000)
    lost_at, has_time = f.occurred_at("lost-date", "lost-time", "분실")
    province = f.choice("province", "시·도", PROVINCES)
    district = f.text("district", "시·군·구", 20)
    lost_place = f.text("lost-place", "상세 장소", 100, required=False)
    name, phone, email = f.contact()
    lat, lng = f.coordinates()
    return NewLostItem(
        title=title, category=category, description=description, lost_at=lost_at, has_time=has_time,
        province=province, district=district, lost_place=lost_place, contact_name=name,
        contact_phone=phone, contact_email=email, lat=lat, lng=lng, user_id=user_id,
    )
