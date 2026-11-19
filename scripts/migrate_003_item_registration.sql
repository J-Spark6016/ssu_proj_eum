-- 분실물·습득물 등록 기능을 위한 변경입니다. 이미 found_items 테이블이 있는 DB에서 한 번만 실행하세요.
-- (새로 설치하는 경우 mysql_schema.sql에 모두 포함되어 있으므로 실행하지 않아도 됩니다.)
-- migrate_002_found_items_region.sql을 먼저 실행해 둔 상태여야 합니다.
-- SQL editor가 한 번에 한 문장만 실행하면 ①~④를 하나씩 실행하세요.

-- ① 습득물: 좌표를 비워 둘 수 있게 하고, 등록 화면의 입력 항목 컬럼을 추가
ALTER TABLE found_items
    MODIFY lat DECIMAL(9, 6) NULL,
    MODIFY lng DECIMAL(9, 6) NULL,
    ADD COLUMN has_time TINYINT(1) NOT NULL DEFAULT 1 AFTER district,
    ADD COLUMN found_place VARCHAR(100) NOT NULL DEFAULT '' AFTER has_time,
    ADD COLUMN description TEXT NULL AFTER found_place,
    ADD COLUMN custody VARCHAR(20) NOT NULL DEFAULT 'self' AFTER description,
    ADD COLUMN contact_name VARCHAR(30) NOT NULL DEFAULT '' AFTER custody,
    ADD COLUMN contact_phone VARCHAR(20) NOT NULL DEFAULT '' AFTER contact_name,
    ADD COLUMN contact_email VARCHAR(254) NOT NULL DEFAULT '' AFTER contact_phone,
    ADD COLUMN contact_public TINYINT(1) NOT NULL DEFAULT 0 AFTER contact_email,
    ADD COLUMN user_id INT NULL AFTER contact_public;

-- ② 습득물 등록자 연결 (회원이 탈퇴하면 글은 남기고 user_id만 비웁니다)
ALTER TABLE found_items
    ADD CONSTRAINT fk_found_items_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL;

-- ③ 분실물 테이블
CREATE TABLE IF NOT EXISTS lost_items (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    category VARCHAR(20) NOT NULL,
    description TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT '찾는 중',
    lost_at DATETIME NOT NULL,
    has_time TINYINT(1) NOT NULL DEFAULT 1,
    province VARCHAR(20) NOT NULL,
    district VARCHAR(20) NOT NULL,
    place_name VARCHAR(100) NOT NULL DEFAULT '',
    lat DECIMAL(9, 6) NULL,
    lng DECIMAL(9, 6) NULL,
    contact_name VARCHAR(30) NOT NULL,
    contact_phone VARCHAR(20) NOT NULL,
    contact_email VARCHAR(254) NOT NULL DEFAULT '',
    user_id INT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_lost_items_lost_at (lost_at),
    CONSTRAINT fk_lost_items_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ④ 사진 테이블
CREATE TABLE IF NOT EXISTS item_photos (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    item_type VARCHAR(10) NOT NULL,
    item_id INT NOT NULL,
    position TINYINT NOT NULL,
    content_type VARCHAR(20) NOT NULL,
    data MEDIUMBLOB NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_item_photos_item (item_type, item_id, position)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
