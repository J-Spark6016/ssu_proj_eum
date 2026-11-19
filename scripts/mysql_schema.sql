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

-- 습득물. 홈 지도 핀과 경로 매칭(/api/items/nearby, /api/routes/.../matches)에 쓰입니다.
-- found_at은 한국 시간(KST) 기준으로 저장합니다.
CREATE TABLE IF NOT EXISTS found_items (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    category VARCHAR(20) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT '보관중',
    place_name VARCHAR(100) NOT NULL,
    lat DECIMAL(9, 6) NOT NULL,
    lng DECIMAL(9, 6) NOT NULL,
    found_at DATETIME NOT NULL,
    province VARCHAR(20) NOT NULL DEFAULT '',
    district VARCHAR(20) NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_found_items_lat_lng (lat, lng),
    INDEX idx_found_items_found_at (found_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
