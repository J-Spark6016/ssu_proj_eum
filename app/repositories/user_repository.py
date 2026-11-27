"""사용자 모델, 저장소 인터페이스 및 로컬 개발용 메모리 저장소."""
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


class UserRepositoryTimeoutError(Exception):
    """사용자 저장소의 연결 또는 요청이 제한 시간 안에 완료되지 않았습니다."""


class UserRepository(ABC):
    @abstractmethod
    def delete_account(self, user_id: int, password_hash: str) -> bool: ...
    @abstractmethod
    def replace_password(self, user_id: int, old_hash: str, new_hash: str) -> bool: ...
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

    def replace_password(self, user_id: int, old_hash: str, new_hash: str) -> bool:
        with self._lock:
            user = self._users.get(user_id)
            if user is None or user.password_hash != old_hash:
                return False
            user.password_hash = new_hash
            return True

    def delete_account(self, user_id: int, password_hash: str) -> bool:
        with self._lock:
            user = self._users.get(user_id)
            if user is None or user.password_hash != password_hash:
                return False
            del self._users[user_id]
            return True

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
