"""MySQL의 user_routes 테이블에 이동 경로를 저장합니다."""
from __future__ import annotations

import json
from contextlib import contextmanager

import mysql.connector
from mysql.connector.errors import ConnectionTimeoutError, ReadTimeoutError, WriteTimeoutError

from .route_repository import Route, RouteRepository
from .user_repository import UserRepositoryTimeoutError

_SUMMARY_COLUMNS = "id, user_id, name, range_start, range_end, created_at"


class MySQLRouteRepository(RouteRepository):
    def __init__(self, settings: dict) -> None:
        # MySQLUserRepository.settings와 같은 접속 설정(TLS 포함)을 그대로 씁니다.
        self._settings = settings

    @contextmanager
    def _connection(self):
        try:
            with mysql.connector.connect(**self._settings) as connection:
                yield connection
        except (ConnectionTimeoutError, ReadTimeoutError, WriteTimeoutError) as error:
            raise UserRepositoryTimeoutError() from error

    def create(self, user_id, name, range_start, range_end, data) -> Route:
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "INSERT INTO user_routes (user_id, name, range_start, range_end, route_data) VALUES (%s, %s, %s, %s, %s)",
                (user_id, name, range_start, range_end, json.dumps(data, separators=(",", ":"))),
            )
            cursor.execute(f"SELECT {_SUMMARY_COLUMNS} FROM user_routes WHERE id = %s", (cursor.lastrowid,))
            route = Route(**cursor.fetchone(), data=data)
            connection.commit()
            return route

    def list_summaries(self, user_id) -> list[Route]:
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                f"SELECT {_SUMMARY_COLUMNS} FROM user_routes WHERE user_id = %s ORDER BY id DESC", (user_id,)
            )
            return [Route(**row) for row in cursor.fetchall()]

    def find(self, user_id, route_id) -> Route | None:
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                f"SELECT {_SUMMARY_COLUMNS}, route_data FROM user_routes WHERE id = %s AND user_id = %s",
                (route_id, user_id),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            raw = row.pop("route_data")
            return Route(**row, data=json.loads(raw))

    def delete(self, user_id, route_id) -> bool:
        with self._connection() as connection, connection.cursor() as cursor:
            cursor.execute("DELETE FROM user_routes WHERE id = %s AND user_id = %s", (route_id, user_id))
            deleted = cursor.rowcount > 0
            connection.commit()
            return deleted
