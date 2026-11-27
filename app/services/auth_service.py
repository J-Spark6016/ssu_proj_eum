"""인증 로직: 입력 형식 확인, 비밀번호 해시 비교, 회원가입."""
from __future__ import annotations

import re

from werkzeug.security import check_password_hash, generate_password_hash

from ..repositories.user_repository import DuplicateLoginIdError, User, UserRepository

# signup.js의 규칙과 같게 맞춥니다. 규칙을 바꾸면 두 곳을 함께 바꿔주세요.
LOGIN_ID_PATTERN = re.compile(r"^(?=.*[a-z])(?=.*\d)[a-z\d]{6,20}$")

# 없는 아이디로 로그인할 때도 해시 비교를 한 번 해서,
# 응답 시간 차이로 "존재하는 아이디인지" 추측하지 못하게 합니다.
_DUMMY_HASH = generate_password_hash("dummy-password-for-timing")


def is_valid_login_id(login_id: str) -> bool:
    return bool(LOGIN_ID_PATTERN.fullmatch(login_id))


def is_valid_password(password: str) -> bool:
    return (
        8 <= len(password) <= 20
        and re.search(r"[a-zA-Z]", password) is not None
        and re.search(r"\d", password) is not None
        and re.search(r"[^a-zA-Z\d\s]", password) is not None
        and re.search(r"\s", password) is None
    )


class AuthError(Exception):
    """화면에 그대로 보여줄 수 있는 인증 오류. code는 화면이 어느 입력란에 표시할지 정하는 데 씁니다."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


ID_RULE_MESSAGE = "아이디는 영문 소문자와 숫자를 섞어 6~20자로 입력해주세요."
PASSWORD_RULE_MESSAGE = "비밀번호는 영문, 숫자, 특수문자를 모두 포함해 8~20자로 입력해주세요."
DUPLICATE_MESSAGE = "이미 사용 중인 아이디입니다."


class AuthService:
    def __init__(self, users: UserRepository) -> None:
        self.users = users

    def authenticate(self, login_id: str, password: str) -> User | None:
        """아이디·비밀번호가 맞으면 User, 아니면 None. 어느 쪽이 틀렸는지는 알려주지 않습니다."""
        user = self.users.find_by_login_id(login_id)
        if user is None:
            check_password_hash(_DUMMY_HASH, password)
            return None
        if not check_password_hash(user.password_hash, password):
            return None
        return user

    def get_user(self, user_id: int) -> User | None:
        return self.users.find_by_id(user_id)

    def change_password(self, user: User, current: str, new: str) -> str:
        if not check_password_hash(user.password_hash, current):
            raise AuthError("INVALID_CURRENT_PASSWORD", "현재 비밀번호가 올바르지 않아요.")
        if not is_valid_password(new):
            raise AuthError("INVALID_PASSWORD", PASSWORD_RULE_MESSAGE)
        if check_password_hash(user.password_hash, new):
            raise AuthError("PASSWORD_UNCHANGED", "현재와 다른 비밀번호를 입력해주세요.")
        new_hash = generate_password_hash(new)
        if not self.users.replace_password(user.id, user.password_hash, new_hash):
            raise AuthError("STALE_PASSWORD", "비밀번호가 변경됐어요. 다시 로그인해주세요.")
        return new_hash

    def delete_account(self, user: User, password: str) -> None:
        if not check_password_hash(user.password_hash, password):
            raise AuthError("INVALID_CURRENT_PASSWORD", "비밀번호가 올바르지 않아요.")
        if not self.users.delete_account(user.id, user.password_hash):
            raise AuthError("STALE_PASSWORD", "계정 정보가 변경됐어요. 다시 로그인해주세요.")

    # ── 회원가입 ────────────────────────────────────────────────
    def is_login_id_available(self, login_id: str) -> bool:
        if not is_valid_login_id(login_id):
            raise AuthError("INVALID_LOGIN_ID", ID_RULE_MESSAGE)
        return self.users.find_by_login_id(login_id) is None

    def register(self, login_id: str, password: str, nickname: str | None = None) -> User:
        if not is_valid_login_id(login_id):
            raise AuthError("INVALID_LOGIN_ID", ID_RULE_MESSAGE)
        if not is_valid_password(password):
            raise AuthError("INVALID_PASSWORD", PASSWORD_RULE_MESSAGE)
        try:
            # 닉네임 입력란이 아직 없어서 우선 아이디를 닉네임으로 씁니다.
            return self.users.create(login_id, generate_password_hash(password), nickname or login_id)
        except DuplicateLoginIdError:
            raise AuthError("DUPLICATE_LOGIN_ID", DUPLICATE_MESSAGE) from None
