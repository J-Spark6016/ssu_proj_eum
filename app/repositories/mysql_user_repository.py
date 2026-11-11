"""MySQL의 users 테이블에 사용자 정보를 저장합니다."""
from __future__ import annotations

import mysql.connector
from mysql.connector.errorcode import ER_DUP_ENTRY
from mysql.connector.errors import IntegrityError

from .user_repository import DuplicateLoginIdError, User, UserRepository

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
        ssl_ca: str | None = None,
    ) -> None:
        self._settings = {
            "host": host,
            "port": port,
            "database": database,
            "user": user,
            "password": password,
            "use_pure": True,
            "ssl_verify_cert": True,
            "ssl_verify_identity": True,
            "connection_timeout": 15,
            "read_timeout": 15,
            "write_timeout": 15,
            "allow_local_infile": False,
        }
        if ssl_ca:
            self._settings["ssl_ca"] = ssl_ca

    def _connect(self):
        return mysql.connector.connect(**self._settings)

    def _find(self, query: str, value: str | int) -> User | None:
        with self._connect() as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute(query, (value,))
            row = cursor.fetchone()
            return User(**row) if row else None

    def find_by_id(self, user_id: int) -> User | None:
        return self._find(f"{_SELECT_USER} WHERE id = %s", user_id)

    def find_by_login_id(self, login_id: str) -> User | None:
        return self._find(f"{_SELECT_USER} WHERE login_id = %s", login_id)

    def create(self, login_id: str, password_hash: str, nickname: str) -> User:
        with self._connect() as connection, connection.cursor(dictionary=True) as cursor:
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
