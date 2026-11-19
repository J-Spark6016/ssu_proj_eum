CREATE TABLE IF NOT EXISTS users (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    login_id VARCHAR(20) COLLATE utf8mb4_0900_bin NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    nickname VARCHAR(30) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 회원이 등록한 분실·습득 신고. occurred_date/time은 입력한 한국 현지 날짜·시간입니다.
-- created_at/consented_at은 UTC 기준으로 저장하고 화면에서 한국 시간으로 표시합니다.
CREATE TABLE IF NOT EXISTS items (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    report_type ENUM('lost', 'found') NOT NULL,
    title VARCHAR(100) NOT NULL,
    category VARCHAR(30) NOT NULL,
    description VARCHAR(1000) NOT NULL,
    occurred_date DATE NOT NULL,
    occurred_time TIME NULL,
    province VARCHAR(30) NOT NULL,
    district VARCHAR(50) NOT NULL,
    location_detail VARCHAR(255) NULL,
    latitude DECIMAL(10,7) NULL,
    longitude DECIMAL(10,7) NULL,
    custody_type ENUM('self', 'institution') NULL,
    storage_place VARCHAR(255) NULL,
    contact_name VARCHAR(50) NOT NULL,
    contact_phone VARCHAR(20) NOT NULL,
    contact_email VARCHAR(254) NULL,
    contact_visibility ENUM('private', 'public') NOT NULL DEFAULT 'private',
    consented_at DATETIME NOT NULL,
    status ENUM('open', 'resolved') NOT NULL DEFAULT 'open',
    created_at DATETIME NOT NULL DEFAULT (UTC_TIMESTAMP()),
    INDEX idx_items_user_created (user_id, created_at, id),
    INDEX idx_items_type_status_date (report_type, status, occurred_date, id),
    INDEX idx_items_region_category_date (province, district, category, occurred_date),
    INDEX idx_items_location (latitude, longitude),
    CONSTRAINT fk_items_user FOREIGN KEY (user_id) REFERENCES users (id),
    CONSTRAINT chk_items_coordinates CHECK (
        (latitude IS NULL AND longitude IS NULL)
        OR (latitude IS NOT NULL AND longitude IS NOT NULL
            AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)
    ),
    CONSTRAINT chk_items_occurred_time CHECK (
        occurred_time IS NULL OR occurred_time BETWEEN '00:00:00' AND '23:59:59'
    ),
    CONSTRAINT chk_items_found_storage CHECK (
        report_type = 'lost'
        OR (custody_type IS NOT NULL AND storage_place IS NOT NULL
            AND CHAR_LENGTH(TRIM(storage_place)) > 0)
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 사진 파일은 별도 저장소에 올리고 URL을 저장합니다. sort_order=1이 대표 사진입니다.
-- 순서 범위와 게시글별 중복 제한으로 사진을 최대 5장까지 저장할 수 있습니다.
CREATE TABLE IF NOT EXISTS item_photos (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    item_id INT NOT NULL,
    image_url VARCHAR(1024) NOT NULL,
    sort_order TINYINT UNSIGNED NOT NULL,
    created_at DATETIME NOT NULL DEFAULT (UTC_TIMESTAMP()),
    UNIQUE KEY uq_item_photos_order (item_id, sort_order),
    CONSTRAINT fk_item_photos_item FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE CASCADE,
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
