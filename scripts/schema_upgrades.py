"""이미 만들어진 DB에 새 칸을 추가하는 업그레이드. 여러 번 실행해도 안전합니다."""


def _names(cursor):
    return {row["name"] if isinstance(row, dict) else row[0] for row in cursor.fetchall()}


def item_photos_changes(cursor) -> list[str]:
    """기존 사진 테이블에 URL 조회 인덱스가 없으면 추가할 변경 목록."""
    cursor.execute(
        "SELECT DISTINCT INDEX_NAME AS name FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'item_photos'"
    )
    if "idx_item_photos_url" not in _names(cursor):
        return ["ADD INDEX idx_item_photos_url (image_url(64))"]
    return []


def upgrade_item_photos(cursor) -> bool:
    """기존 사진 테이블에 인덱스를 보완하고, 바뀐 것이 있으면 True."""
    changes = item_photos_changes(cursor)
    if changes:
        cursor.execute("ALTER TABLE item_photos " + ", ".join(changes))
    return bool(changes)
