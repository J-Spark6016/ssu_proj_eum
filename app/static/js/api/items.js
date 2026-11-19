/*
 * 습득물 API 호출 모듈. 화면 코드는 window.EumItems의 함수만 사용합니다. (서버: app/routes/items.py)
 *
 *   EumItems.nearby(lat, lng, radius) → { ok: true, radius, items } | { ok: false, code, message }
 *
 * Live Server·파일로 열었을 때(EumAuth.mode === "mock")는 서버가 없어 SERVER_REQUIRED 오류를 돌려줍니다.
 */
(() => {
  const NETWORK_ERROR = { ok: false, code: "NETWORK_ERROR", message: "서버에 연결할 수 없습니다. 잠시 후 다시 시도해주세요." };
  const SERVER_REQUIRED = { ok: false, code: "SERVER_REQUIRED", message: "서버(python run.py)로 열어야 쓸 수 있어요." };

  async function nearby(lat, lng, radius) {
    if (window.EumAuth && window.EumAuth.mode === "mock") return SERVER_REQUIRED;
    let response;
    try {
      response = await fetch(`/api/items/nearby?lat=${encodeURIComponent(lat)}&lng=${encodeURIComponent(lng)}&radius=${encodeURIComponent(radius)}`, {
        credentials: "same-origin",
      });
    } catch {
      return NETWORK_ERROR;
    }
    const data = await response.json().catch(() => ({}));
    if (response.ok) return { ok: true, ...data };
    return { ok: false, code: data.code || "UNKNOWN_ERROR", message: data.message || "요청을 처리하지 못했습니다." };
  }

  async function register(formData) {
    if (window.EumAuth && window.EumAuth.mode === "mock") return SERVER_REQUIRED;
    let response;
    try {
      response = await fetch("/api/items", {
        method: "POST",
        headers: { "X-Requested-With": "XMLHttpRequest" },
        body: formData,
        credentials: "same-origin",
      });
    } catch {
      return { ...NETWORK_ERROR, message: "저장 응답을 확인하지 못했어요. 같은 화면에서 다시 등록해 주세요." };
    }
    const data = await response.json().catch(() => ({}));
    if (response.ok && data.item) return { ok: true, ...data };
    return { ok: false, code: data.code || "UNKNOWN_ERROR", field: data.field,
      message: data.message || "등록에 실패했습니다. 입력 내용을 확인하고 다시 시도해 주세요." };
  }

  async function registration(id) {
    let response;
    try {
      response = await fetch(`/api/items/${encodeURIComponent(id)}`, { credentials: "same-origin" });
    } catch {
      return NETWORK_ERROR;
    }
    const data = await response.json().catch(() => ({}));
    return response.ok ? { ok: true, ...data } : { ok: false, ...data };
  }

  window.EumItems = { nearby, register, registration };
})();
