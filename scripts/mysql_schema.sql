CREATE TABLE IF NOT EXISTS users (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    login_id VARCHAR(20) COLLATE utf8mb4_0900_bin NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    nickname VARCHAR(30) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 기존 습득물과 회원의 분실·습득 신고를 함께 저장합니다.
-- 기존 데이터의 id/title/status/place_name/lat/lng/found_at을 그대로 사용합니다.
-- 기존 샘플은 user_id가 NULL, report_type은 found입니다.
-- found_at은 한국 현지 날짜·시각, created_at/consented_at은 UTC입니다.
-- 시간 미입력 시 found_at에는 해당 날짜 00:00을, occurred_time에는 NULL을 저장합니다.
CREATE TABLE IF NOT EXISTS found_items (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_id INT NULL,
    submission_key CHAR(36) NULL,
    report_type ENUM('lost', 'found') NOT NULL DEFAULT 'found',
    title VARCHAR(100) NOT NULL,
    category VARCHAR(30) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT '보관중',
    place_name VARCHAR(255) NOT NULL DEFAULT '',
    lat DECIMAL(10,7) NULL,
    lng DECIMAL(10,7) NULL,
    found_at DATETIME NOT NULL,
    occurred_time TIME NULL,
    province VARCHAR(30) NOT NULL DEFAULT '',
    district VARCHAR(50) NOT NULL DEFAULT '',
    description VARCHAR(1000) NOT NULL DEFAULT '',
    location_detail VARCHAR(255) NULL,
    custody_type ENUM('self', 'institution') NULL,
    contact_name VARCHAR(50) NULL,
    contact_phone VARCHAR(20) NULL,
    contact_email VARCHAR(254) NULL,
    contact_visibility ENUM('private', 'public') NOT NULL DEFAULT 'private',
    consented_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT (UTC_TIMESTAMP()),
    UNIQUE KEY uq_found_items_submission (user_id, submission_key),
    INDEX idx_found_items_lat_lng (lat, lng),
    INDEX idx_found_items_found_at (found_at),
    INDEX idx_found_items_user_created (user_id, created_at, id),
    INDEX idx_found_items_type_status_date (report_type, status, found_at, id),
    INDEX idx_found_items_region_category_date (province, district, category, found_at),
    CONSTRAINT fk_found_items_user FOREIGN KEY (user_id) REFERENCES users (id),
    CONSTRAINT chk_found_items_coordinates CHECK (
        (lat IS NULL AND lng IS NULL)
        OR (lat IS NOT NULL AND lng IS NOT NULL
            AND lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180)
    ),
    CONSTRAINT chk_found_items_occurred_time CHECK (
        occurred_time IS NULL OR occurred_time BETWEEN '00:00:00' AND '23:59:59'
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 같은 사진을 참조하는 여러 물품이 이미지 바이트를 공유합니다.
CREATE TABLE IF NOT EXISTS item_photo_assets (
    image_url VARCHAR(64) NOT NULL PRIMARY KEY,
    content_type VARCHAR(20) NOT NULL,
    image_data MEDIUMBLOB NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 물품의 사진 URL과 표시 순서를 저장합니다.
CREATE TABLE IF NOT EXISTS item_photos (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    item_id INT NOT NULL,
    image_url VARCHAR(1024) NOT NULL,
    sort_order TINYINT UNSIGNED NOT NULL,
    created_at DATETIME NOT NULL DEFAULT (UTC_TIMESTAMP()),
    UNIQUE KEY uq_item_photos_order (item_id, sort_order),
    INDEX idx_item_photos_url (image_url(64)),
    CONSTRAINT fk_item_photos_found_item FOREIGN KEY (item_id) REFERENCES found_items (id) ON DELETE CASCADE,
    CONSTRAINT chk_item_photos_order CHECK (sort_order BETWEEN 1 AND 5)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 사용자가 저장한 이동 경로. route_data에 {paths, activities, visits}를 JSON으로 저장합니다.
-- range_start/range_end는 경로 기간(epoch 밀리초)입니다.
CREATE TABLE IF NOT EXISTS user_routes (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    name VARCHAR(50) NOT NULL,
    range_start BIGINT NOT NULL,
    range_end BIGINT NOT NULL,
    route_data JSON NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_user_routes_user (user_id, id),
    CONSTRAINT fk_user_routes_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS item_inquiries (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    item_id INT NOT NULL,
    sender_id INT NOT NULL,
    message VARCHAR(500) NOT NULL,
    reply VARCHAR(500) NULL,
    created_at DATETIME NOT NULL DEFAULT (UTC_TIMESTAMP()),
    replied_at DATETIME NULL,
    UNIQUE KEY uq_item_inquiry_sender (item_id, sender_id),
    CONSTRAINT fk_item_inquiry_item FOREIGN KEY (item_id) REFERENCES found_items (id) ON DELETE CASCADE,
    CONSTRAINT fk_item_inquiry_sender FOREIGN KEY (sender_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
