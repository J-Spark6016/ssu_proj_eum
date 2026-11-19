/*
 * 습득물 API 호출 모듈. 화면 코드는 window.EumItems의 함수만 사용합니다. (서버: app/routes/items.py)
 *
 *   EumItems.nearby(lat, lng, radius) → { ok: true, radius, items } | { ok: false, code, message }
 *   EumItems.list({type, province, district, category, startDate, endDate}) → { ok: true, items } | { ok: false, ... }
 *   EumItems.filters() → { ok: true, regions: {시·도: [시·군·구]}, categories } | { ok: false, ... }
 *   EumItems.registerFound(formData) / EumItems.registerLost(formData)
 *       → { ok: true, item: {..., registrationNumber, photoUrl} } | { ok: false, code, message, field? }
 *       field는 잘못 입력한 칸의 input id입니다. (예: "contact-phone")
 *
 * Live Server·파일로 열었을 때(EumAuth.mode === "mock")는 서버가 없어 SERVER_REQUIRED 오류를 돌려줍니다.
 */
(() => {
  const NETWORK_ERROR = { ok: false, code: "NETWORK_ERROR", message: "서버에 연결할 수 없습니다. 잠시 후 다시 시도해주세요." };
  const SERVER_REQUIRED = { ok: false, code: "SERVER_REQUIRED", message: "서버(python run.py)로 열어야 쓸 수 있어요." };

  async function get(path, params) {
    if (window.EumAuth && window.EumAuth.mode === "mock") return SERVER_REQUIRED;
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(params || {})) {
      if (value !== undefined && value !== null && value !== "") query.set(key, value);
    }
    const url = query.toString() ? `${path}?${query}` : path;
    let response;
    try {
      response = await fetch(url, { credentials: "same-origin" });
    } catch {
      return NETWORK_ERROR;
    }
    const data = await response.json().catch(() => ({}));
    if (response.ok) return { ok: true, ...data };
    return { ok: false, code: data.code || "UNKNOWN_ERROR", message: data.message || "요청을 처리하지 못했습니다." };
  }

  async function postForm(path, formData) {
    if (window.EumAuth && window.EumAuth.mode === "mock") return SERVER_REQUIRED;
    let response;
    try {
      // Content-Type은 브라우저가 multipart 경계와 함께 직접 붙이도록 지정하지 않습니다.
      response = await fetch(path, { method: "POST", body: formData, credentials: "same-origin" });
    } catch {
      return NETWORK_ERROR;
    }
    const data = await response.json().catch(() => ({}));
    if (response.ok) return { ok: true, ...data };
    return { ok: false, code: data.code || "UNKNOWN_ERROR", field: data.field,
             message: data.message || "요청을 처리하지 못했습니다." };
  }

  const nearby = (lat, lng, radius) => get("/api/items/nearby", { lat, lng, radius });
  const list = (filters) => get("/api/items", filters);
  const filters = () => get("/api/items/filters");

  const registerFound = (formData) => postForm("/api/items/found", formData);
  const registerLost = (formData) => postForm("/api/items/lost", formData);

  window.EumItems = { nearby, list, filters, registerFound, registerLost };
})();
