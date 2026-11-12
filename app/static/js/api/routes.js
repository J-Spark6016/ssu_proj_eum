/*
 * 이동 경로 API 호출 모듈. 화면 코드는 window.EumRoutes의 함수만 사용합니다. (서버: app/routes/journey.py)
 *
 *   EumRoutes.list()                    → { ok: true, routes } | { ok: false, code, message }
 *   EumRoutes.get(id)                   → { ok: true, route }
 *   EumRoutes.save(route)               → { ok: true, route: 요약 }   (로그인 필요)
 *   EumRoutes.remove(id)                → { ok: true }
 *   EumRoutes.matches(route, radius)    → { ok: true, radius, items }  저장하지 않은 경로 주변 습득물
 *   EumRoutes.matchesSaved(id, radius)  → { ok: true, radius, items }  저장된 경로 주변 습득물
 *
 * Live Server·파일로 열었을 때(EumAuth.mode === "mock")는 서버가 없어 SERVER_REQUIRED 오류를 돌려줍니다.
 */
(() => {
  const NETWORK_ERROR = { ok: false, code: "NETWORK_ERROR", message: "서버에 연결할 수 없습니다. 잠시 후 다시 시도해주세요." };
  const SERVER_REQUIRED = { ok: false, code: "SERVER_REQUIRED", message: "서버(python run.py)로 열어야 쓸 수 있어요." };

  async function request(method, path, body) {
    if (window.EumAuth && window.EumAuth.mode === "mock") return SERVER_REQUIRED;
    let response;
    try {
      response = await fetch(`/api/routes${path}`, {
        method,
        headers: body ? { "Content-Type": "application/json" } : undefined,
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

  window.EumRoutes = {
    list: () => request("GET", ""),
    get: (id) => request("GET", `/${id}`),
    save: (route) => request("POST", "", route),
    remove: (id) => request("DELETE", `/${id}`),
    matches: (route, radius) => request("POST", "/matches", { ...route, radius }),
    matchesSaved: (id, radius) => request("GET", `/${id}/matches?radius=${encodeURIComponent(radius)}`),
  };
})();
