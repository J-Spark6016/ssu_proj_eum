-- 이미 found_items 테이블을 만든 DB에 지역 컬럼(시·도, 시·군·구)을 추가합니다. 한 번만 실행하세요.
-- 분실·습득 신고까지 지원하는 현재 스키마로 업그레이드하려면 python -m scripts.init_items_db를 사용하세요.
-- (새로 설치하는 경우 mysql_schema.sql에 이미 포함되어 있으므로 실행하지 않아도 됩니다.)
-- SQL editor가 한 번에 한 문장만 실행하면 ①, ②를 따로 실행하세요.

-- ① 컬럼과 인덱스 추가
ALTER TABLE found_items
    ADD COLUMN province VARCHAR(20) NOT NULL DEFAULT '' AFTER found_at,
    ADD COLUMN district VARCHAR(20) NOT NULL DEFAULT '' AFTER province,
    ADD INDEX idx_found_items_found_at (found_at);

-- ② 이미 넣은 샘플 습득물(전부 서울)의 지역 채우기
UPDATE found_items
SET province = '서울특별시',
    district = CASE title
        WHEN '검은 뿔테 안경' THEN '강남구'
        WHEN '노트북 파우치' THEN '마포구'
        ELSE '동작구'
    END
WHERE province = '';
