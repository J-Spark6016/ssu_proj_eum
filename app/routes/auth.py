"""인증 API: /api/auth/login, /api/auth/logout, /api/auth/me, /api/auth/check-id, /api/auth/signup

응답 형식
  성공: { "user": { "id", "loginId", "nickname" } }
  실패: { "code": "<오류 코드>", "message": "<화면에 보여줄 문구>" }
"""
import hashlib
import hmac

from flask import Blueprint, current_app, jsonify, request, session

from ..repositories.user_repository import UserRepositoryTimeoutError
from ..services.auth_service import AuthError, AuthService

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _service() -> AuthService:
    return current_app.extensions["auth_service"]


def _error(status: int, code: str, message: str):
    return jsonify(code=code, message=message), status


def _credentials() -> tuple[str, str]:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return "", ""
    login_id = data.get("loginId")
    password = data.get("password")
    return login_id.strip() if isinstance(login_id, str) else "", password if isinstance(password, str) else ""


def session_user():
    user_id = session.get("user_id")
    user = _service().get_user(user_id) if user_id is not None else None
    if user is None:
        return None
    stamp = session.get("auth_stamp", "")
    if not isinstance(stamp, str) or not hmac.compare_digest(stamp, _auth_stamp(user)):
        session.clear()
        return None
    return user


def _auth_stamp(user):
    return _stamp_hash(user.password_hash)


def _stamp_hash(password_hash):
    key = current_app.secret_key
    return hmac.new(key.encode() if isinstance(key, str) else key, password_hash.encode(), hashlib.sha256).hexdigest()


@bp.post("/login")
def login():
    login_id, password = _credentials()

    if not login_id or not password:
        return _error(400, "MISSING_FIELDS", "아이디와 비밀번호를 입력해주세요.")

    user = _service().authenticate(login_id, password)
    if user is None:
        return _error(401, "INVALID_CREDENTIALS", "아이디 또는 비밀번호를 확인해주세요.")

    session.clear()  # 로그인 전 세션을 버려 세션 고정 공격을 막습니다.
    session["user_id"] = user.id
    session["auth_stamp"] = _auth_stamp(user)
    response = jsonify(user=user.to_public_dict())
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.post("/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@bp.get("/me")
def me():
    user = session_user()
    if user is None:
        session.clear()
        return _error(401, "NOT_LOGGED_IN", "로그인이 필요합니다.")
    response = jsonify(user=user.to_public_dict())
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.post("/password")
def change_password():
    if request.headers.get("X-Requested-With") != "XMLHttpRequest":
        return _error(403, "INVALID_ORIGIN", "계정 화면에서 다시 요청해 주세요.")
    origin = request.headers.get("Origin")
    if origin and origin != request.host_url.rstrip("/"):
        return _error(403, "INVALID_ORIGIN", "계정 화면에서 다시 요청해 주세요.")
    user = session_user()
    if user is None:
        return _error(401, "NOT_LOGGED_IN", "로그인이 필요합니다.")
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("currentPassword"), str) or not isinstance(data.get("newPassword"), str):
        return _error(400, "INVALID_FIELDS", "비밀번호를 확인해 주세요.")
    if len(data["currentPassword"]) > 128 or len(data["newPassword"]) > 128:
        return _error(400, "INVALID_FIELDS", "비밀번호를 확인해 주세요.")
    new_hash = _service().change_password(user, data["currentPassword"], data["newPassword"])
    session["auth_stamp"] = _stamp_hash(new_hash)
    return jsonify(ok=True)


@bp.post("/withdraw")
def withdraw():
    if request.headers.get("X-Requested-With") != "XMLHttpRequest" or (request.headers.get("Origin") and request.headers["Origin"] != request.host_url.rstrip("/")):
        return _error(403, "INVALID_ORIGIN", "계정 화면에서 다시 요청해 주세요.")
    user = session_user()
    if user is None:
        return _error(401, "NOT_LOGGED_IN", "로그인이 필요합니다.")
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("password"), str) or len(data["password"]) > 128:
        return _error(400, "INVALID_FIELDS", "비밀번호를 확인해 주세요.")
    _service().delete_account(user, data["password"])
    route_repo = current_app.extensions["route_service"].routes
    if hasattr(route_repo, "delete_all_for_user"):
        route_repo.delete_all_for_user(user.id)
    session.clear()
    return jsonify(ok=True)


# ── 회원가입 ──────────────────────────────────────────────────
# 상태 코드: 400 형식 오류(INVALID_LOGIN_ID, INVALID_PASSWORD), 409 중복(DUPLICATE_LOGIN_ID)
_STATUS_BY_CODE = {"DUPLICATE_LOGIN_ID": 409, "STALE_PASSWORD": 409}


@bp.errorhandler(AuthError)
def handle_auth_error(error: AuthError):
    return _error(_STATUS_BY_CODE.get(error.code, 400), error.code, error.message)


@bp.errorhandler(UserRepositoryTimeoutError)
def handle_db_timeout(_error_detail: UserRepositoryTimeoutError):
    current_app.logger.warning("User database timed out in %s", request.endpoint)
    return _error(503, "DB_TIMEOUT", "데이터베이스 응답이 늦어지고 있어요. 잠시 후 다시 시도해주세요.")


@bp.get("/check-id")
def check_id():
    login_id = request.args.get("loginId", "").strip()
    return jsonify(available=_service().is_login_id_available(login_id))


@bp.post("/signup")
def signup():
    login_id, password = _credentials()
    user = _service().register(login_id, password)
    return jsonify(user=user.to_public_dict()), 201
