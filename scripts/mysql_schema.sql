CREATE TABLE IF NOT EXISTS users (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    login_id VARCHAR(20) COLLATE utf8mb4_0900_bin NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    nickname VARCHAR(30) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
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

-- 습득물. 홈 지도 핀과 경로 매칭(/api/items/nearby, /api/routes/.../matches), 목록에 쓰입니다.
-- found_at은 한국 시간(KST) 기준으로 저장합니다. 습득 시간을 모르면 has_time = 0, 시각은 00:00.
-- lat/lng는 습득 장소 좌표입니다. 주소를 좌표로 바꾸지 못하면 NULL이고, 지도·경로 매칭에서 빠집니다.
-- place_name은 현재 보관 장소, found_place는 습득한 상세 장소입니다.
-- contact_* 는 등록자 연락처로, 공개 API에서는 내보내지 않습니다.
CREATE TABLE IF NOT EXISTS found_items (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    category VARCHAR(20) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT '보관중',
    place_name VARCHAR(100) NOT NULL,
    lat DECIMAL(9, 6) NULL,
    lng DECIMAL(9, 6) NULL,
    found_at DATETIME NOT NULL,
    province VARCHAR(20) NOT NULL DEFAULT '',
    district VARCHAR(20) NOT NULL DEFAULT '',
    has_time TINYINT(1) NOT NULL DEFAULT 1,
    found_place VARCHAR(100) NOT NULL DEFAULT '',
    description TEXT NULL,
    custody VARCHAR(20) NOT NULL DEFAULT 'self',
    contact_name VARCHAR(30) NOT NULL DEFAULT '',
    contact_phone VARCHAR(20) NOT NULL DEFAULT '',
    contact_email VARCHAR(254) NOT NULL DEFAULT '',
    contact_public TINYINT(1) NOT NULL DEFAULT 0,
    user_id INT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_found_items_lat_lng (lat, lng),
    INDEX idx_found_items_found_at (found_at),
    CONSTRAINT fk_found_items_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 분실물. 분실물 등록 화면(items/register-lost.html)에서 저장합니다. 연락처는 공개하지 않습니다.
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

-- 분실물·습득물 사진. item_type('found'|'lost') + item_id로 물건을 가리키고, position 0이 대표 사진입니다.
-- 브라우저에서 긴 변 1280px JPEG로 줄여 보내므로 한 장에 보통 수백 KB입니다.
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
