"""등록 폼 검증, 이미지 정리와 신고 등록을 처리합니다. 사진은 item_photos.image_data(DB)에 저장합니다."""
from __future__ import annotations

import io
import math
import re
import warnings
from datetime import date, datetime, time, timezone
from pathlib import Path
from uuid import UUID, uuid4

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_PHOTO_BYTES = 10 * 1024 * 1024   # 올리는 사진 한 장의 최대 크기
MAX_PHOTOS = 5
MAX_PHOTO_EDGE = 2048                # DB에 넣기 전에 긴 변을 이 크기까지 줄입니다.
MAX_STORED_PNG_BYTES = 5 * 1024 * 1024  # 줄여도 큰 PNG(사진을 PNG로 저장한 경우 등)는 JPG로 바꿉니다.
CONTENT_TYPES = {"jpg": "image/jpeg", "png": "image/png"}
CATEGORIES = ("지갑", "휴대폰", "이어폰", "가방", "우산", "의류", "기타")
PROVINCES = {"서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시",
             "울산광역시", "세종특별자치시", "경기도", "강원특별자치도", "충청북도", "충청남도",
             "전북특별자치도", "전라남도", "경상북도", "경상남도", "제주특별자치도"}


class ItemError(Exception):
    def __init__(self, status: int, code: str, message: str, field: str | None = None):
        self.status, self.code, self.message, self.field = status, code, message, field


def _text(form, field, maximum, required=True):
    value = form.get(field, "").strip()
    if (required and not value) or len(value) > maximum:
        raise ItemError(400, "INVALID_FIELD", "입력 항목의 내용과 길이를 확인해 주세요.", field)
    return value or None


def _coordinates(form):
    """등록 화면이 상세 장소를 Google 지도로 변환해 보낸 lat/lng. 없거나 범위를 벗어나면 (None, None)."""
    try:
        lat, lng = float(form.get("lat", "")), float(form.get("lng", ""))
    except ValueError:
        return None, None
    if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
        return None, None
    return round(lat, 7), round(lng, 7)  # DB 컬럼: DECIMAL(10,7)


def normalize_item(form):
    report_type = form.get("report-type")
    if report_type not in {"lost", "found"}:
        raise ItemError(400, "INVALID_FIELD", "분실·습득 구분을 확인해 주세요.", "report-type")
    try:
        submission_key = str(UUID(form.get("submission-key", "")))
    except (ValueError, AttributeError):
        raise ItemError(400, "INVALID_SUBMISSION", "등록 요청을 새로 시작해 주세요.") from None
    prefix = "lost" if report_type == "lost" else "found"
    try:
        occurred_date = date.fromisoformat(form.get(f"{prefix}-date", ""))
    except ValueError:
        raise ItemError(400, "INVALID_FIELD", "올바른 날짜를 입력해 주세요.", f"{prefix}-date") from None
    raw_time = form.get(f"{prefix}-time", "")
    if raw_time and not re.fullmatch(r"\d{2}:\d{2}", raw_time):
        raise ItemError(400, "INVALID_FIELD", "올바른 시간을 입력해 주세요.", f"{prefix}-time")
    try:
        occurred_time = time.fromisoformat(raw_time) if raw_time else None
    except ValueError:
        raise ItemError(400, "INVALID_FIELD", "올바른 시간을 입력해 주세요.", f"{prefix}-time") from None
    latitude, longitude = _coordinates(form)
    data = {"submission_key": submission_key, "report_type": report_type, "occurred_date": occurred_date,
            "occurred_time": occurred_time, "latitude": latitude, "longitude": longitude,
            "consented_at": datetime.now(timezone.utc).replace(tzinfo=None)}
    for column, field, maximum, required in (
        ("title", "item-name", 100, True), ("category", "category", 30, True),
        ("description", "description", 1000, True), ("province", "province", 30, True),
        ("district", "district", 50, True), ("location_detail", f"{prefix}-place", 255, False),
        ("contact_name", "contact-name", 50, True), ("contact_phone", "contact-phone", 20, True),
        ("contact_email", "contact-email", 254, False),
    ):
        data[column] = _text(form, field, maximum, required)
    if data["category"] not in CATEGORIES:
        raise ItemError(400, "INVALID_FIELD", "물건 종류를 선택해 주세요.", "category")
    if data["province"] not in PROVINCES:
        raise ItemError(400, "INVALID_FIELD", "시·도를 선택해 주세요.", "province")
    if not re.fullmatch(r"\+?[0-9() -]{7,20}", data["contact_phone"]) or not 7 <= len(re.sub(r"\D", "", data["contact_phone"])) <= 15:
        raise ItemError(400, "INVALID_FIELD", "휴대전화 번호를 확인해 주세요.", "contact-phone")
    if data["contact_email"] and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", data["contact_email"]):
        raise ItemError(400, "INVALID_FIELD", "이메일을 확인해 주세요.", "contact-email")
    if form.get("consent") != "on":
        raise ItemError(400, "CONSENT_REQUIRED", "개인정보 수집 및 이용에 동의해 주세요.", "consent")
    data["custody_type"] = form.get("custody") if report_type == "found" else None
    data["storage_place"] = _text(form, "storage-place", 255) if report_type == "found" else None
    if report_type == "found" and data["custody_type"] not in {"self", "institution"}:
        raise ItemError(400, "INVALID_FIELD", "보관 주체를 선택해 주세요.", "custody")
    data["contact_visibility"] = form.get("visibility", "private") if report_type == "found" else "private"
    if data["contact_visibility"] not in {"private", "public"}:
        raise ItemError(400, "INVALID_FIELD", "연락처 공개 범위를 확인해 주세요.", "visibility")
    return data


def normalize_photos(files):
    """올린 사진을 검사하고 [(확장자, 바이트)]로 돌려줍니다. 메타데이터(EXIF·GPS)는 지우고 크기를 줄입니다."""
    photos = [photo for photo in files if photo.filename]
    if len(photos) > MAX_PHOTOS:
        raise ItemError(400, "INVALID_PHOTOS", "사진은 최대 5장까지 등록할 수 있어요.", "photos")
    result = []
    for photo in photos:
        raw = photo.stream.read(MAX_PHOTO_BYTES + 1)
        if len(raw) > MAX_PHOTO_BYTES:
            raise ItemError(400, "INVALID_PHOTOS", "사진은 한 장당 10MB 이하여야 해요.", "photos")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(raw)) as source:
                    file_format = source.format
                    if file_format not in {"JPEG", "PNG"} or source.width * source.height > 25_000_000:
                        raise ValueError("Unsupported image")
                    image = ImageOps.exif_transpose(source).convert("RGB" if file_format == "JPEG" else "RGBA")
                    image.info.clear()
                    image.thumbnail((MAX_PHOTO_EDGE, MAX_PHOTO_EDGE), Image.Resampling.LANCZOS)
                    result.append(_encode(image, file_format))
        except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise ItemError(400, "INVALID_PHOTOS", "JPG·PNG 사진을 확인해 주세요. 사진은 최대 2,500만 화소까지 지원해요.", "photos") from None
    return result


def _encode(image, file_format):
    output = io.BytesIO()
    if file_format == "PNG":
        image.save(output, format="PNG", optimize=True)
        if output.tell() <= MAX_STORED_PNG_BYTES:
            return "png", output.getvalue()
        # 투명 배경은 흰색으로 채워 JPG로 저장합니다.
        background = Image.new("RGB", image.size, "white")
        background.paste(image, mask=image.getchannel("A"))
        image, output = background, io.BytesIO()
    image.save(output, format="JPEG", quality=85, optimize=True)
    return "jpg", output.getvalue()


class ItemService:
    def __init__(self, repository, upload_dir: Path):
        self.repository = repository
        # 예전 방식(서버 폴더)으로 저장된 사진을 계속 보여 주기 위한 폴더입니다. 새 사진은 쓰지 않습니다.
        self.upload_dir = upload_dir

    def _require_repository(self):
        if self.repository is None:
            raise ItemError(503, "DB_NOT_CONFIGURED", "등록하려면 MySQL 연결 설정이 필요합니다.")

    def get(self, user_id, item_id):
        self._require_repository()
        item = self.repository.find(user_id, item_id)
        if item is None:
            raise ItemError(404, "ITEM_NOT_FOUND", "등록 정보를 찾을 수 없습니다.")
        return item

    def register(self, user_id, form, files):
        self._require_repository()
        data = normalize_item(form)
        existing = self.repository.find_submission(user_id, data["submission_key"])
        if existing:
            return existing
        photos = [
            {"url": f"/api/items/photos/{uuid4().hex}.{extension}",
             "content_type": CONTENT_TYPES[extension], "data": content}
            for extension, content in normalize_photos(files)
        ]
        # 신고와 사진을 한 트랜잭션으로 저장하므로, 실패하면 둘 다 남지 않습니다.
        return self.repository.create(user_id, data, photos)

    def photo(self, filename):
        """사진 주소의 파일 이름으로 DB에 저장된 사진을 찾습니다. → (content_type, bytes) 또는 None"""
        if self.repository is None:
            return None
        return self.repository.find_photo(f"/api/items/photos/{filename}")
