"""공개 CSV 파일 세 개를 배포용 교통시설 좌표 파일로 변환합니다."""

import argparse
import csv
import gzip
import io
from pathlib import Path
from tempfile import TemporaryDirectory

from app.services.public_locations import LOCATION_FILE


CAPITAL_REGION = {"서울특별시", "인천광역시", "경기도"}


def read_rows(path, columns):
    data = path.read_bytes()
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        content = data.decode("cp949")
    rows = csv.DictReader(io.StringIO(content, newline=""))
    if not set(columns).issubset(rows.fieldnames or []):
        raise ValueError(f"{path.name}: 필요한 열이 없습니다. {', '.join(columns)}")
    return rows


def point(latitude, longitude):
    try:
        lat, lng = float(latitude), float(longitude)
    except (TypeError, ValueError):
        return None
    if 32 <= lat <= 39 and 124 <= lng <= 132:
        return lat, lng
    return None


def stations(path):
    columns = ("역한글명칭", "호선명칭", "환승역Y좌표", "환승역X좌표")
    for row in read_rows(path, columns):
        name, line, lat, lng = (row[column] for column in columns)
        name = name.partition("(")[0].strip()
        if name:
            station = name if name.endswith("역") else f"{name}역"
            location = point(lat, lng)
            yield station, location
            line = line.partition("(")[0].strip()
            if line:
                yield f"{line} {station}", location


def stops(path):
    columns = ("정류장명", "도시명", "위도", "경도")
    for row in read_rows(path, columns):
        name, city, lat, lng = (row[column] for column in columns)
        if city.strip().partition(" ")[0] in CAPITAL_REGION:
            name = name.strip()
            if name:
                stop = name if name.endswith(("정류장", "정류소")) else f"{name} 정류장"
                yield stop, point(lat, lng)


def depots(path):
    names = ("사업장명", "소재지도로명주소", "소재지지번주소")
    for row in read_rows(path, (*names, "위도", "경도")):
        location = point(row["위도"], row["경도"])
        for column in names:
            yield row[column].strip(), location


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stations_csv", type=Path)
    parser.add_argument("stops_csv", type=Path)
    parser.add_argument("depots_csv", type=Path)
    args = parser.parse_args()
    locations = set()
    for dataset in (stations(args.stations_csv), stops(args.stops_csv), depots(args.depots_csv)):
        records = {(name, *location) for name, location in dataset if name and location}
        if not records:
            parser.error("좌표가 없는 원본 CSV가 있습니다.")
        print(f"교통시설 좌표 {len(records):,}행")
        locations.update(records)

    content = io.StringIO(newline="")
    csv.writer(content, lineterminator="\n").writerows(sorted(locations))
    LOCATION_FILE.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=LOCATION_FILE.parent) as staging:
        output = Path(staging) / LOCATION_FILE.name
        output.write_bytes(gzip.compress(content.getvalue().encode("utf-8"), mtime=0))
        output.replace(LOCATION_FILE)
    print(f"{LOCATION_FILE.name} · {len(locations):,}행")


if __name__ == "__main__":
    main()
