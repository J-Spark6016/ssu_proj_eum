const form = document.querySelector(".login-form");
const loginId = document.querySelector("#login-id");
const password = document.querySelector("#login-password");
const passwordToggle = document.querySelector(".password-toggle");
const remember = document.querySelector("#login-remember");
const errorBox = document.querySelector("#login-error");
const submitButton = form.querySelector(".login-submit");
const submitLabel = submitButton.textContent;

const SAVED_ID_KEY = "eum.savedLoginId";
const HOME_URL = "../home/index.html";

// ── 비밀번호 표시/숨김 ─────────────────────────────────────────
passwordToggle.addEventListener("click", () => {
  const visible = password.type === "password";
  password.type = visible ? "text" : "password";
  const icon = passwordToggle.querySelector("img");
  icon.dataset.themeLight = visible ? "../../static/icons/eye.svg" : "../../static/icons/login-eye-off.svg";
  icon.dataset.themeDark = icon.dataset.themeLight.replace(".svg", "-dark.svg");
  icon.src = icon.dataset.themeLight;
  if (window.EUMTheme) EUMTheme.sync();
  passwordToggle.setAttribute("aria-pressed", String(visible));
  passwordToggle.setAttribute("aria-label", visible ? "비밀번호 숨기기" : "비밀번호 표시");
});

// ── 아이디 저장 (아이디만 저장합니다. 비밀번호는 절대 저장하지 않습니다) ──
function readSavedId() {
  try { return localStorage.getItem(SAVED_ID_KEY); } catch { return null; }
}
function writeSavedId(value) {
  try {
    if (value) localStorage.setItem(SAVED_ID_KEY, value);
    else localStorage.removeItem(SAVED_ID_KEY);
  } catch { /* 저장소를 쓸 수 없는 환경이면 무시 */ }
}
const savedId = readSavedId();
if (savedId) {
  loginId.value = savedId;
  remember.checked = true;
}

// ── 회원가입 직후: 안내 문구를 띄우고 가입한 아이디를 채웁니다 ──────────
function takeJoinedId() {
  try {
    const id = sessionStorage.getItem("eum.joinedLoginId");
    sessionStorage.removeItem("eum.joinedLoginId");
    return id;
  } catch { return null; }
}
const joinedId = takeJoinedId();
if (joinedId) {
  const notice = document.createElement("div");
  notice.className = "login-notice";
  notice.setAttribute("role", "status");
  const icon = document.createElement("img");
  icon.src = "../../static/icons/login-info.svg";
  icon.dataset.themeLight = icon.src;
  icon.dataset.themeDark = icon.src.replace(".svg", "-dark.svg");
  icon.alt = "";
  icon.width = 20;
  icon.height = 20;
  const text = document.createElement("p");
  text.textContent = "회원가입이 완료되었습니다. 가입한 아이디로 로그인해주세요.";
  notice.append(icon, text);
  document.querySelector(".login-content").prepend(notice);
  loginId.value = joinedId;
  password.focus();
}

// ── 로그인 후 이동할 주소: ?next=/app/templates/... (같은 사이트 주소만 허용) ──
function nextUrl() {
  const next = new URLSearchParams(location.search).get("next");
  if (!next || !next.startsWith("/") || next.startsWith("//")) return HOME_URL;

  try {
    const url = new URL(next, location.origin);
    if (url.origin === location.origin) return url.href;
  } catch {
    // 브라우저가 해석할 수 없는 주소는 홈으로 보냅니다.
  }
  return HOME_URL;
}

// ── 오류 표시 ─────────────────────────────────────────────────
function showError(message, inputs) {
  errorBox.textContent = message;
  errorBox.hidden = false;
  for (const input of [loginId, password]) {
    if (inputs.includes(input)) input.setAttribute("aria-invalid", "true");
    else input.removeAttribute("aria-invalid");
  }
}
function clearError() {
  errorBox.hidden = true;
  loginId.removeAttribute("aria-invalid");
  password.removeAttribute("aria-invalid");
}
loginId.addEventListener("input", clearError);
password.addEventListener("input", clearError);

function setLoading(loading) {
  submitButton.disabled = loading;
  submitButton.textContent = loading ? "로그인 중…" : submitLabel;
  form.setAttribute("aria-busy", String(loading));
}

// ── 제출 ─────────────────────────────────────────────────────
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (submitButton.disabled) return;

  const id = loginId.value.trim();
  const pw = password.value;
  if (!id) { showError("아이디를 입력해주세요.", [loginId]); loginId.focus(); return; }
  if (!pw) { showError("비밀번호를 입력해주세요.", [password]); password.focus(); return; }

  clearError();
  setLoading(true);
  const result = await EumAuth.login(id, pw);

  if (result.ok) {
    writeSavedId(remember.checked ? id : null);
    location.assign(nextUrl());
    return;
  }

  setLoading(false);
  if (result.code === "INVALID_CREDENTIALS") {
    showError(result.message, [loginId, password]);
    password.value = "";
    password.focus();
  } else {
    showError(result.message, []);
  }
});
