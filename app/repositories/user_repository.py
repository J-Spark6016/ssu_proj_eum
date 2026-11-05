"""사용자 저장소.

지금은 MemoryUserRepository(서버 메모리에 보관, 재시작하면 초기화)를 씁니다.
DB를 붙일 때는 UserRepository를 상속한 새 클래스를 만들어 같은 메서드를 구현하고,
app/__init__.py에서 저장소만 바꾸면 됩니다. 서비스·라우트·화면 코드는 바꿀 필요가 없습니다.

예상 테이블 구조 (DB 구현 시 참고):
    CREATE TABLE users (
        id            INTEGER PRIMARY KEY AUTO_INCREMENT,
        login_id      VARCHAR(20)  NOT NULL UNIQUE,
        password_hash VARCHAR(255) NOT NULL,
        nickname      VARCHAR(30)  NOT NULL,
        created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock

from werkzeug.security import generate_password_hash


@dataclass
class User:
    id: int
    login_id: str
    password_hash: str
    nickname: str
    created_at: datetime = field(default_factory=datetime.now)

    def to_public_dict(self) -> dict:
        """화면에 내려줄 정보. 비밀번호 해시는 절대 포함하지 않습니다."""
        return {"id": self.id, "loginId": self.login_id, "nickname": self.nickname}


class DuplicateLoginIdError(Exception):
    """이미 존재하는 아이디로 create()를 호출했을 때. DB 구현에서는 UNIQUE 제약 위반을 이 예외로 바꿔 올립니다."""


class UserRepository(ABC):
    @abstractmethod
    def find_by_id(self, user_id: int) -> User | None: ...

    @abstractmethod
    def find_by_login_id(self, login_id: str) -> User | None: ...

    @abstractmethod
    def create(self, login_id: str, password_hash: str, nickname: str) -> User:
        """새 사용자를 저장합니다. 아이디가 이미 있으면 DuplicateLoginIdError."""


class MemoryUserRepository(UserRepository):
    """서버 메모리에 사용자를 보관합니다. 서버를 재시작하면 데이터가 사라집니다."""

    def __init__(self) -> None:
        self._users: dict[int, User] = {}
        self._next_id = 1
        self._lock = Lock()

    def find_by_id(self, user_id: int) -> User | None:
        return self._users.get(user_id)

    def find_by_login_id(self, login_id: str) -> User | None:
        return next((u for u in self._users.values() if u.login_id == login_id), None)

    def create(self, login_id: str, password_hash: str, nickname: str) -> User:
        with self._lock:
            if self.find_by_login_id(login_id):
                raise DuplicateLoginIdError(login_id)
            user = User(self._next_id, login_id, password_hash, nickname)
            self._users[user.id] = user
            self._next_id += 1
            return user

    def seed_test_users(self) -> None:
        """개발용 테스트 계정. 회원가입 규칙(아이디 영소문자+숫자 6~20자, 비밀번호 영문·숫자·특수문자 8~20자)을 지킵니다."""
        for login_id, password, nickname in [
            ("test1234", "test1234!", "테스트"),
            ("eum2026", "eum2026!!", "이음"),
        ]:
            if not self.find_by_login_id(login_id):
                self.create(login_id, generate_password_hash(password), nickname)
