"""등록 폼 검증, 이미지 저장과 신고 등록을 처리합니다."""
from __future__ import annotations

import io
import logging
import re
import warnings
from datetime import date, datetime, time, timezone
from pathlib import Path
from uuid import UUID, uuid4

from PIL import Image, ImageOps, UnidentifiedImageError

from ..repositories.mysql_item_repository import ExistingInquiryError, ItemRepositoryError, StaleItemError

MAX_PHOTO_BYTES = 10 * 1024 * 1024
MAX_PHOTOS = 5
MAX_PHOTO_EDGE = 2048
MAX_STORED_PNG_BYTES = 5 * 1024 * 1024
CONTENT_TYPES = {"jpg": "image/jpeg", "png": "image/png"}
CATEGORIES = ("지갑", "휴대폰", "이어폰", "가방", "우산", "의류", "기타")
PROVINCES = {"서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시",
             "울산광역시", "세종특별자치시", "경기도", "강원특별자치도", "충청북도", "충청남도",
             "전북특별자치도", "전라남도", "경상북도", "경상남도", "제주특별자치도"}
PHOTO_NAME_PATTERN = re.compile(r"[0-9a-f]{32}\.(jpg|png)")
logger = logging.getLogger(__name__)


class ItemError(Exception):
    def __init__(self, status: int, code: str, message: str, field: str | None = None):
        self.status, self.code, self.message, self.field = status, code, message, field


def _text(form, field, maximum, required=True):
    value = form.get(field, "").strip()
    if (required and not value) or len(value) > maximum:
        raise ItemError(400, "INVALID_FIELD", "입력 항목의 내용과 길이를 확인해 주세요.", field)
    return value or None


def normalize_item(form, *, new=True):
    report_type = form.get("report-type")
    if report_type not in {"lost", "found"}:
        raise ItemError(400, "INVALID_FIELD", "분실·습득 구분을 확인해 주세요.", "report-type")
    submission_key = None
    if new:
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
    data = {"submission_key": submission_key, "report_type": report_type, "occurred_date": occurred_date,
            "occurred_time": occurred_time, "latitude": None, "longitude": None,
            "consented_at": datetime.now(timezone.utc).replace(tzinfo=None)}
    lat = form.get("latitude", form.get("lat", "")).strip()
    lng = form.get("longitude", form.get("lng", "")).strip()
    if lat or lng:
        try:
            latitude, longitude = float(lat), float(lng)
        except ValueError:
            latitude = longitude = float("nan")
        if -90 <= latitude <= 90 and -180 <= longitude <= 180:
            data.update(latitude=latitude, longitude=longitude)
        elif "latitude" in form or "longitude" in form:
            raise ItemError(400, "INVALID_LOCATION", "지도 위치를 다시 선택해 주세요.", f"{prefix}-place")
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
        background = Image.new("RGB", image.size, "white")
        background.paste(image, mask=image.getchannel("A"))
        image, output = background, io.BytesIO()
    image.save(output, format="JPEG", quality=85, optimize=True)
    return "jpg", output.getvalue()


def _photo_records(photos):
    return [{"url": f"/api/items/photos/{uuid4().hex}.{extension}",
             "content_type": CONTENT_TYPES[extension], "data": data} for extension, data in photos]


class ItemService:
    def __init__(self, repository, upload_dir: Path):
        self.repository = repository
        self.upload_dir = upload_dir

    def _require_repository(self):
        if self.repository is None:
            raise ItemError(503, "DB_NOT_CONFIGURED", "물품을 등록하거나 관리하려면 MySQL 연결 설정이 필요해요.")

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
        return self.repository.create(user_id, data, _photo_records(normalize_photos(files)))

    def photo(self, filename):
        if self.repository is not None:
            return self.repository.find_photo(f"/api/items/photos/{filename}")
        return None

    def list_owned(self, user_id, filters):
        self._require_repository()
        return self.repository.search(filters, owner_id=user_id)

    def editable(self, user_id, item_id):
        self._require_repository()
        return self._owned_result(self.repository.editable(user_id, item_id))

    def edit(self, user_id, item_id, form, files):
        self._require_repository()
        data = normalize_item(form, new=False)
        retained = list(dict.fromkeys(form.getlist("retained-photo")))
        photos = normalize_photos(files)
        if len(retained) + len(photos) > MAX_PHOTOS:
            raise ItemError(400, "INVALID_PHOTOS", "사진은 최대 5장까지 등록할 수 있어요.", "photos")
        revision = form.get("revision", "")
        if not re.fullmatch(r"[0-9a-f]{64}", revision):
            raise ItemError(400, "INVALID_REVISION", "수정 화면을 다시 열어 주세요.")
        try:
            item = self._owned_result(self.repository.edit(user_id, item_id, data, retained, _photo_records(photos), revision))
        except StaleItemError:
            raise ItemError(409, "STALE_ITEM", "게시글이 변경됐어요. 수정 화면을 다시 열어 주세요.") from None
        self._delete_photos(item["removedPhotos"])

    def resolve(self, user_id, item_id):
        self._require_repository()
        return self._owned_result(self.repository.resolve(user_id, item_id))

    def remove(self, user_id, item_id):
        self._require_repository()
        self._delete_photos(self._owned_result(self.repository.remove(user_id, item_id)))

    def inquiries(self, user_id, item_id):
        self._require_repository()
        return self._owned_result(self.repository.inquiries(user_id, item_id))

    def inquire(self, user_id, item_id, message):
        self._require_repository()
        try:
            if not self.repository.inquire(user_id, item_id, message):
                raise ItemError(404, "INQUIRY_UNAVAILABLE", "이 게시글에는 문의를 보낼 수 없어요.")
        except ExistingInquiryError:
            raise ItemError(409, "INQUIRY_EXISTS", "이 물품에 이미 문의를 보냈어요.") from None

    def reply(self, user_id, item_id, inquiry_id, message):
        self._require_repository()
        if not self.repository.reply(user_id, item_id, inquiry_id, message):
            raise ItemError(404, "INQUIRY_UNAVAILABLE", "답변할 문의를 찾을 수 없어요.")

    @staticmethod
    def _owned_result(result):
        if result is None:
            raise ItemError(404, "ITEM_NOT_FOUND", "등록 정보를 찾을 수 없어요.")
        return result

    def _delete_photos(self, urls):
        for url in urls:
            prefix, _, name = url.rpartition("/")
            if prefix == "/api/items/photos" and PHOTO_NAME_PATTERN.fullmatch(name):
                try:
                    if not self.repository.has_photo(url):
                        (self.upload_dir / name).unlink(missing_ok=True)
                except (OSError, ItemRepositoryError):
                    logger.warning("등록에서 제거한 사진 파일을 삭제하지 못했습니다.")
