"""Windows에서 프로젝트 전용 MySQL을 시작하고 새 개발 DB를 준비합니다."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import time
import urllib.request
import zipfile
from pathlib import Path

import mysql.connector

from scripts.migrate_item_photos import legacy_photo_directory, migrate_item_photos
from scripts.schema_upgrades import upgrade_item_photos

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "instance" / "mysql-local"
VERSION = "8.4.13"
PACKAGE = f"mysql-{VERSION}-winx64"
# MySQL 공식 다운로드 페이지에 게시된 Windows ZIP 검증값.
ZIP_MD5 = "7b94489d5524dea9b27097068bea25a8"
PORT = 3306


def mysql_home() -> Path:
    home = LOCAL / PACKAGE
    if (home / "bin" / "mysqld.exe").is_file():
        return home

    archive = ROOT / "instance" / "mysql-download" / f"{PACKAGE}.zip"
    archive.parent.mkdir(parents=True, exist_ok=True)
    if not archive.exists():
        print(f"MySQL {VERSION} 공식 Windows ZIP을 다운로드합니다.", flush=True)
        partial = archive.with_suffix(".part")
        url = f"https://cdn.mysql.com/Downloads/MySQL-8.4/{archive.name}"
        with urllib.request.urlopen(url, timeout=60) as response, partial.open("wb") as file:
            shutil.copyfileobj(response, file)
        partial.replace(archive)

    with archive.open("rb") as file:
        checksum = hashlib.file_digest(file, lambda: hashlib.md5(usedforsecurity=False)).hexdigest()
    if checksum != ZIP_MD5:
        raise ValueError(f"다운로드 검증에 실패했습니다. 파일을 확인해 주세요. {archive}")
    with zipfile.ZipFile(archive) as package:
        package.extractall(LOCAL)
    return home


def create_certificates() -> None:
    if all((LOCAL / name).is_file() for name in ("ca.pem", "server-cert.pem", "server-key.pem")):
        return
    openssl = shutil.which("openssl")
    if openssl is None:
        git = shutil.which("git")
        candidate = Path(git).resolve().parent.parent / "mingw64" / "bin" / "openssl.exe" if git else None
        if candidate is None or not candidate.is_file():
            raise ValueError("Git for Windows 또는 OpenSSL이 필요합니다.")
        openssl = str(candidate)

    # PC의 인증서 저장소를 변경하지 않고 이 프로젝트에서만 이 CA를 사용합니다.
    ca_key = LOCAL / "ca-key.pem"
    server_request = LOCAL / "server.csr"
    server_extensions = LOCAL / "server.ext"
    server_extensions.write_text(
        "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n"
        "extendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost,IP:127.0.0.1\n",
        encoding="ascii",
    )
    for args in (
        ["req", "-x509", "-newkey", "rsa:2048", "-noenc", "-sha256", "-days", "3650",
         "-subj", "/CN=EUM Local MySQL CA", "-addext", "basicConstraints=critical,CA:TRUE",
         "-addext", "keyUsage=critical,keyCertSign,cRLSign", "-keyout", "ca-key.pem", "-out", "ca.pem"],
        ["req", "-new", "-newkey", "rsa:2048", "-noenc", "-subj", "/CN=localhost",
         "-keyout", "server-key.pem", "-out", "server.csr"],
        ["x509", "-req", "-in", "server.csr", "-CA", "ca.pem", "-CAkey", "ca-key.pem",
         "-CAcreateserial", "-sha256", "-days", "3650", "-extfile", "server.ext", "-out", "server-cert.pem"],
    ):
        subprocess.run([openssl, *args], cwd=LOCAL, check=True, capture_output=True)
    for file in (ca_key, server_request, server_extensions):
        file.unlink()


def connected_port() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=1):
            return True
    except OSError:
        return False


def start_mysql(home: Path, first_start: Path) -> subprocess.Popen | None:
    if connected_port():
        return None

    config = LOCAL / "my.ini"
    command = [str(home / "bin" / "mysqld.exe"), f"--defaults-file={config}"]
    if first_start.exists():
        command.append(f"--init-file={first_start}")
    with (LOCAL / "start.log").open("ab") as log:
        return subprocess.Popen(
            command, cwd=LOCAL, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
        )


def connect_admin(password: str, process: subprocess.Popen | None):
    for attempt in range(25):
        try:
            return mysql.connector.connect(user="root", password=password, **connection_options())
        except mysql.connector.Error as error:
            if process is None or process.poll() is not None or attempt == 24:
                raise ValueError(f"로컬 MySQL에 연결할 수 없습니다. 포트 {PORT}와 {LOCAL / 'mysql.log'}를 확인해 주세요. ({error.errno})") from None
            time.sleep(1)


def connection_options() -> dict:
    return {
        "host": "127.0.0.1", "port": PORT, "connection_timeout": 2, "use_pure": True,
        "ssl_ca": str(LOCAL / "ca.pem"), "ssl_verify_cert": True, "ssl_verify_identity": True,
        "autocommit": True, "allow_local_infile": False,
    }


def configure_env(credentials: dict[str, str]) -> None:
    env_path = ROOT / ".env"
    source = env_path if env_path.exists() else ROOT / ".env.example"
    original = source.read_text(encoding="utf-8")
    previous = LOCAL / "previous.env"
    if env_path.exists() and not previous.exists():
        shutil.copyfile(env_path, previous)
    updates = {
        "DB_HOST": "127.0.0.1", "DB_PORT": str(PORT), "DB_NAME": "eum_dev", "DB_USER": "eum_app",
        "DB_PASSWORD": credentials["app"], "DB_SSL_CA": (LOCAL / "ca.pem").as_posix(),
        "SECRET_KEY": credentials["session"], "SESSION_COOKIE_SECURE": "0",
    }
    lines = [line for line in original.splitlines()
             if line.partition("=")[0].strip() not in updates]
    lines += [f"{key}={value}" for key, value in updates.items()]
    replacement = LOCAL / "project.env.tmp"
    replacement.write_text("\n".join(lines) + "\n", encoding="utf-8")
    replacement.replace(env_path)


def setup(start_only: bool) -> None:
    credentials_file = LOCAL / "credentials.json"
    first_start = LOCAL / "first-start.sql"
    home = LOCAL / PACKAGE
    config_path = LOCAL / "my.ini"
    if start_only and not (credentials_file.is_file() and config_path.is_file()):
        raise ValueError("먼저 --start 없이 실행해 로컬 DB를 초기화해 주세요.")
    if not start_only:
        if connected_port() and not config_path.is_file():
            raise ValueError(f"포트 {PORT}를 사용하는 서버가 이미 있습니다. 기존 MySQL 직접 연결 절차를 사용해 주세요.")
        home = mysql_home()
        LOCAL.mkdir(parents=True, exist_ok=True)
        create_certificates()
        data = LOCAL / "data"
        config_path.write_text(
            "[mysqld]\n"
            f'\nbasedir="{home.as_posix()}"\ndatadir="{data.as_posix()}"\n'
            f"port={PORT}\nbind-address=127.0.0.1\nmysqlx=OFF\nrequire_secure_transport=ON\n"
            f'ssl-ca="{(LOCAL / "ca.pem").as_posix()}"\nssl-cert="{(LOCAL / "server-cert.pem").as_posix()}"\n'
            f'ssl-key="{(LOCAL / "server-key.pem").as_posix()}"\nlog-error="{(LOCAL / "mysql.log").as_posix()}"\n',
            encoding="utf-8",
        )
        if not credentials_file.exists():
            if data.exists() and any(data.iterdir()):
                raise ValueError("기존 로컬 데이터에 대응하는 credentials.json을 찾을 수 없습니다.")
            with credentials_file.open("x", encoding="utf-8") as file:
                json.dump({"root": secrets.token_hex(24), "app": secrets.token_hex(24),
                           "session": secrets.token_hex(32)}, file)
        if not (data / "mysql.ibd").is_file():
            credentials = json.loads(credentials_file.read_text(encoding="utf-8"))
            first_start.write_text(
                f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{credentials['root']}' REQUIRE SSL;\n",
                encoding="ascii",
            )
            print("로컬 MySQL 데이터 폴더를 초기화합니다.", flush=True)
            subprocess.run(
                [str(home / "bin" / "mysqld.exe"), f"--defaults-file={config_path}", "--initialize-insecure"],
                cwd=LOCAL, check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
            )

    credentials = json.loads(credentials_file.read_text(encoding="utf-8"))
    if not start_only and "session" not in credentials:
        credentials["session"] = secrets.token_hex(32)
        updated_credentials = LOCAL / "credentials.json.tmp"
        updated_credentials.write_text(json.dumps(credentials), encoding="utf-8")
        updated_credentials.replace(credentials_file)
    process = start_mysql(home, first_start)
    with connect_admin(credentials["root"], process) as connection, connection.cursor(buffered=True) as cursor:
        first_start.unlink(missing_ok=True)
        if not start_only:
            cursor.execute("CREATE DATABASE IF NOT EXISTS eum_dev CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
            cursor.execute("USE eum_dev")
            cursor.execute((ROOT / "scripts" / "mysql_schema.sql").read_text(encoding="utf-8"))
            for _ in cursor.fetchsets():
                pass
            # 기존 DB의 사진 URL 조회 인덱스를 보완합니다.
            if upgrade_item_photos(cursor):
                print("item_photos에 사진 URL 인덱스를 추가했습니다.")
            cursor.execute("CREATE USER IF NOT EXISTS 'eum_app'@'localhost' IDENTIFIED BY %s REQUIRE SSL", (credentials["app"],))
            cursor.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON eum_dev.* TO 'eum_app'@'localhost'")

    app_settings = {**connection_options(), "user": "eum_app", "password": credentials["app"], "database": "eum_dev"}
    with mysql.connector.connect(**app_settings) as connection, connection.cursor(buffered=True) as cursor:
        cursor.execute("SHOW TABLES")
        expected = {"users", "found_items", "item_photos", "item_photo_assets", "item_inquiries", "user_routes"}
        if not expected <= {row[0] for row in cursor.fetchall()}:
            raise ValueError("로컬 DB에 프로젝트 테이블이 준비되지 않았습니다. --start 없이 다시 실행해 주세요.")
    if not start_only:
        migrated = migrate_item_photos(app_settings, legacy_photo_directory())
        if migrated:
            print(f"MySQL로 기존 사진을 이관했습니다. ({migrated}장)")
        configure_env(credentials)
    print(f"로컬 MySQL 연결 확인: 127.0.0.1:{PORT}/eum_dev")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", action="store_true", help="초기화된 로컬 DB만 시작합니다. .env는 그대로 둡니다.")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("Windows용 명령입니다. 다른 OS는 README의 기존 MySQL 연결 절차를 이용해 주세요.")
    try:
        setup(args.start)
    except (OSError, ValueError, subprocess.SubprocessError, mysql.connector.Error) as error:
        if isinstance(error, ValueError):
            raise SystemExit(str(error)) from None
        raise SystemExit(f"로컬 MySQL 준비 실패 ({type(error).__name__}). {LOCAL / 'mysql.log'}를 확인해 주세요.") from None


if __name__ == "__main__":
    main()
