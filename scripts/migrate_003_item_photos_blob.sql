-- 사진을 DB에 저장하기 위해 item_photos에 사진 데이터 칸을 추가합니다. 한 번만 실행하세요.
-- python -m scripts.init_items_db 를 실행해도 같은 변경이 적용됩니다.
-- (새로 설치하는 경우 mysql_schema.sql에 이미 포함되어 있으므로 실행하지 않아도 됩니다.)
-- 기존 행은 image_data가 NULL로 남고, 그 사진은 예전처럼 서버 폴더에서 읽어 보여 줍니다.

ALTER TABLE item_photos
    ADD COLUMN content_type VARCHAR(20) NULL AFTER sort_order,
    ADD COLUMN image_data MEDIUMBLOB NULL AFTER content_type,
    ADD INDEX idx_item_photos_url (image_url(64));
