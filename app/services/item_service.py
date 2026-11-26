"""등록 폼 검증, 이미지 저장과 신고 등록을 처리합니다."""
from __future__ import annotations

import io
import math
import re
import warnings
from datetime import date, datetime, time, timezone
from pathlib import Path
from uuid import UUID, uuid4

from PIL import Image, ImageOps, UnidentifiedImageError

from ..repositories.mysql_item_repository import ItemRepositoryError

MAX_PHOTO_BYTES = 10 * 1024 * 1024
MAX_PHOTOS = 5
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
                    output = io.BytesIO()
                    image.save(output, format=file_format)
                    result.append(("jpg" if file_format == "JPEG" else "png", output.getvalue()))
        except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise ItemError(400, "INVALID_PHOTOS", "JPG·PNG 사진을 확인해 주세요. 사진은 최대 2,500만 화소까지 지원해요.", "photos") from None
    return result


class ItemService:
    def __init__(self, repository, upload_dir: Path):
        self.repository = repository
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
        photos = normalize_photos(files)
        paths = []
        urls = []
        try:
            if photos:
                self.upload_dir.mkdir(parents=True, exist_ok=True)
            for extension, content in photos:
                filename = f"{uuid4().hex}.{extension}"
                path = self.upload_dir / filename
                paths.append(path)
                with path.open("xb") as output:
                    output.write(content)
                urls.append(f"/api/items/photos/{filename}")
            item = self.repository.create(user_id, data, urls)
        except ItemRepositoryError as error:
            # COMMIT 응답이 유실됐다면 저장됐을 수 있으므로 참조 가능한 사진을 보존합니다.
            if not error.outcome_unknown:
                for path in paths:
                    path.unlink(missing_ok=True)
            raise
        except Exception:
            for path in paths:
                path.unlink(missing_ok=True)
            raise
        for path, url in zip(paths, urls):
            if url not in item["photoUrls"]:
                path.unlink(missing_ok=True)
        return item
