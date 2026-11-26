"""이미 만들어진 DB에 새 칸을 추가하는 업그레이드. 여러 번 실행해도 안전합니다."""


def _names(cursor):
    return {row["name"] if isinstance(row, dict) else row[0] for row in cursor.fetchall()}


def item_photos_changes(cursor) -> list[str]:
    """item_photos에 사진을 DB에 저장하는 칸(content_type, image_data)과 사진 주소 인덱스가 없으면 추가할 변경 목록."""
    cursor.execute(
        "SELECT COLUMN_NAME AS name FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'item_photos'"
    )
    columns = _names(cursor)
    changes = []
    if "content_type" not in columns:
        changes.append("ADD COLUMN content_type VARCHAR(20) NULL AFTER sort_order")
    if "image_data" not in columns:
        changes.append("ADD COLUMN image_data MEDIUMBLOB NULL AFTER content_type")
    cursor.execute(
        "SELECT DISTINCT INDEX_NAME AS name FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'item_photos'"
    )
    if "idx_item_photos_url" not in _names(cursor):
        changes.append("ADD INDEX idx_item_photos_url (image_url(64))")
    return changes


def upgrade_item_photos(cursor) -> bool:
    """필요한 칸을 추가하고, 바뀐 것이 있으면 True."""
    changes = item_photos_changes(cursor)
    if changes:
        cursor.execute("ALTER TABLE item_photos " + ", ".join(changes))
    return bool(changes)
