"""MySQL의 users 테이블에 사용자 정보를 저장합니다."""
from __future__ import annotations

from contextlib import contextmanager

import mysql.connector
from mysql.connector.errorcode import ER_DUP_ENTRY
from mysql.connector.errors import ConnectionTimeoutError, IntegrityError, InterfaceError, OperationalError, ReadTimeoutError, WriteTimeoutError

from .user_repository import DuplicateLoginIdError, User, UserRepository, UserRepositoryTimeoutError

_SELECT_USER = "SELECT id, login_id, password_hash, nickname, created_at FROM users"


class MySQLUserRepository(UserRepository):
    def __init__(
        self,
        *,
        host: str,
        port: int,
        database: str,
        user: str,
        password: str,
        connection_timeout: int = 25,
        ssl_ca: str | None = None,
    ) -> None:
        if connection_timeout < 1:
            raise ValueError("DB_CONNECT_TIMEOUT은 1초 이상이어야 합니다.")
        self._settings = {
            "host": host,
            "port": port,
            "database": database,
            "user": user,
            "password": password,
            "use_pure": True,
            "ssl_verify_cert": True,
            "ssl_verify_identity": True,
            "connection_timeout": connection_timeout,
            "read_timeout": 15,
            "write_timeout": 15,
            "allow_local_infile": False,
        }
        if ssl_ca:
            self._settings["ssl_ca"] = ssl_ca

    @property
    def settings(self) -> dict:
        """다른 MySQL 저장소가 같은 접속 설정을 쓰도록 복사본을 내줍니다."""
        return dict(self._settings)

    def _connect(self):
        return mysql.connector.connect(**self._settings)

    @contextmanager
    def _connection(self):
        try:
            with self._connect() as connection:
                yield connection
        except (ConnectionTimeoutError, InterfaceError, OperationalError, ReadTimeoutError, WriteTimeoutError) as error:
            raise UserRepositoryTimeoutError() from error

    def _find(self, query: str, value: str | int) -> User | None:
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute(query, (value,))
            row = cursor.fetchone()
            return User(**row) if row else None

    def find_by_id(self, user_id: int) -> User | None:
        return self._find(f"{_SELECT_USER} WHERE id = %s", user_id)

    def replace_password(self, user_id: int, old_hash: str, new_hash: str) -> bool:
        with self._connection() as connection, connection.cursor() as cursor:
            cursor.execute("UPDATE users SET password_hash = %s WHERE id = %s AND BINARY password_hash = BINARY %s", (new_hash, user_id, old_hash))
            changed = cursor.rowcount == 1
            connection.commit()
            return changed

    def delete_account(self, user_id: int, password_hash: str) -> bool:
        with self._connection() as connection, connection.cursor() as cursor:
            cursor.execute("SELECT id FROM users WHERE id = %s AND BINARY password_hash = BINARY %s FOR UPDATE", (user_id, password_hash))
            if cursor.fetchone() is None:
                return False
            cursor.execute("SELECT DISTINCT p.image_url FROM item_photos p JOIN found_items f ON f.id = p.item_id WHERE f.user_id = %s", (user_id,))
            photos = [row[0] for row in cursor.fetchall()]
            cursor.execute("DELETE FROM found_items WHERE user_id = %s", (user_id,))
            for url in sorted(set(photos)):
                cursor.execute("DELETE a FROM item_photo_assets a LEFT JOIN item_photos p ON p.image_url = a.image_url WHERE a.image_url = %s AND p.id IS NULL", (url,))
            cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
            connection.commit()
            return True

    def find_by_login_id(self, login_id: str) -> User | None:
        return self._find(f"{_SELECT_USER} WHERE login_id = %s", login_id)

    def create(self, login_id: str, password_hash: str, nickname: str) -> User:
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            try:
                cursor.execute(
                    "INSERT INTO users (login_id, password_hash, nickname) VALUES (%s, %s, %s)",
                    (login_id, password_hash, nickname),
                )
            except IntegrityError as error:
                if error.errno == ER_DUP_ENTRY:
                    raise DuplicateLoginIdError(login_id) from None
                raise

            cursor.execute(f"{_SELECT_USER} WHERE id = %s", (cursor.lastrowid,))
            user = User(**cursor.fetchone())
            connection.commit()
            return user
