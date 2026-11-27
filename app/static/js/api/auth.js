/*
 * 인증 API 호출 모듈. 화면 코드는 window.EumAuth의 함수만 사용합니다.
 *
 *   EumAuth.login(loginId, password) → { ok: true, user } | { ok: false, code, message }
 *   EumAuth.logout()                 → { ok: true }
 *   EumAuth.me()                     → { ok: true, user } | { ok: false, code, message }
 *   EumAuth.checkId(loginId)         → { ok: true, available } | { ok: false, code, message }
 *   EumAuth.signup(loginId, password) → { ok: true, user } | { ok: false, code, message }
 *
 * 동작 방식(mode)
 *   - "server": Flask 서버(python run.py)로 열었을 때. /api/auth/... 로 요청합니다.
 *   - "mock"  : Live Server(5500 포트)나 파일로 직접 열었을 때. 서버 없이 화면만 확인하는 용도입니다.
 */
(() => {
  const LIVE_SERVER_PORTS = ["5500", "5501"];
  const mode = location.protocol === "file:" || LIVE_SERVER_PORTS.includes(location.port) ? "mock" : "server";

  const NETWORK_ERROR = { ok: false, code: "NETWORK_ERROR", message: "서버에 연결할 수 없습니다. 잠시 후 다시 시도해주세요." };

  async function request(method, path, body) {
    let response;
    try {
      response = await fetch(`/api/auth${path}`, {
        method,
        headers: body ? { "Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest" } : undefined,
        body: body ? JSON.stringify(body) : undefined,
        credentials: "same-origin",
      });
    } catch {
      return NETWORK_ERROR;
    }
    const data = await response.json().catch(() => ({}));
    if (response.ok) return { ok: true, ...data };
    return { ok: false, code: data.code || "UNKNOWN_ERROR", message: data.message || "요청을 처리하지 못했습니다." };
  }

  const serverApi = {
    login: (loginId, password) => request("POST", "/login", { loginId, password }),
    logout: () => request("POST", "/logout"),
    me: () => request("GET", "/me"),
    checkId: (loginId) => request("GET", `/check-id?loginId=${encodeURIComponent(loginId)}`),
    signup: (loginId, password) => request("POST", "/signup", { loginId, password }),
    changePassword: (currentPassword, newPassword) => request("POST", "/password", { currentPassword, newPassword }),
    withdraw: (password) => request("POST", "/withdraw", { password }),
  };

  // ── mock: 서버의 테스트 계정(app/repositories/user_repository.py)과 같은 계정 ──
  const MOCK_USERS = [
    { id: 1, loginId: "test1234", password: "test1234!", nickname: "테스트" },
    { id: 2, loginId: "eum2026", password: "eum2026!!", nickname: "이음" },
  ];
  const MOCK_SESSION_KEY = "eum.mockSessionUser";
  // mock에서 가입한 계정. 화면 확인 전용이라 비밀번호를 그대로 둡니다. (실제 서버는 해시로만 저장)
  const MOCK_JOINED_KEY = "eum.mockJoinedUsers";
  const ID_RULE = /^(?=.*[a-z])(?=.*\d)[a-z\d]{6,20}$/;
  const joined = {
    all() { try { return JSON.parse(localStorage.getItem(MOCK_JOINED_KEY)) || []; } catch { return []; } },
    add(user) { try { localStorage.setItem(MOCK_JOINED_KEY, JSON.stringify([...joined.all(), user])); } catch { /* 무시 */ } },
  };
  const allMockUsers = () => [...MOCK_USERS, ...joined.all()];
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const store = {
    get() { try { return JSON.parse(sessionStorage.getItem(MOCK_SESSION_KEY)); } catch { return null; } },
    set(user) { try { sessionStorage.setItem(MOCK_SESSION_KEY, JSON.stringify(user)); } catch { /* 저장 불가 시 무시 */ } },
    clear() { try { sessionStorage.removeItem(MOCK_SESSION_KEY); } catch { /* 무시 */ } },
  };

  const mockApi = {
    async login(loginId, password) {
      await wait(400);
      if (!loginId || !password) return { ok: false, code: "MISSING_FIELDS", message: "아이디와 비밀번호를 입력해주세요." };
      const found = allMockUsers().find((u) => u.loginId === loginId && u.password === password);
      if (!found) return { ok: false, code: "INVALID_CREDENTIALS", message: "아이디 또는 비밀번호를 확인해주세요." };
      const user = { id: found.id, loginId: found.loginId, nickname: found.nickname };
      store.set(user);
      return { ok: true, user };
    },
    async logout() { store.clear(); return { ok: true }; },
    async me() {
      const user = store.get();
      return user ? { ok: true, user } : { ok: false, code: "NOT_LOGGED_IN", message: "로그인이 필요합니다." };
    },
    async checkId(loginId) {
      await wait(300);
      if (!ID_RULE.test(loginId)) return { ok: false, code: "INVALID_LOGIN_ID", message: "아이디는 영문 소문자와 숫자를 섞어 6~20자로 입력해주세요." };
      return { ok: true, available: !allMockUsers().some((u) => u.loginId === loginId) };
    },
    async signup(loginId, password) {
      await wait(400);
      if (allMockUsers().some((u) => u.loginId === loginId)) return { ok: false, code: "DUPLICATE_LOGIN_ID", message: "이미 사용 중인 아이디입니다." };
      const user = { id: allMockUsers().length + 1, loginId, password, nickname: loginId };
      joined.add(user);
      return { ok: true, user: { id: user.id, loginId, nickname: loginId } };
    },
  };

  mockApi.changePassword = async () => ({ ok: false, code: "SERVER_REQUIRED", message: "서버에서 다시 시도해주세요." });
  mockApi.withdraw = mockApi.changePassword;
  window.EumAuth = { mode, ...(mode === "mock" ? mockApi : serverApi) };
})();
