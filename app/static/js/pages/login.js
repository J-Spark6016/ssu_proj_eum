// 로그인 화면의 UI만 처리합니다. 인증·저장·전송은 하지 않습니다.
const form = document.querySelector(".login-form");
const password = document.querySelector("#login-password");
const passwordToggle = document.querySelector(".password-toggle");
passwordToggle.addEventListener("click", () => {
  const visible = password.type === "password";
  password.type = visible ? "text" : "password";
  passwordToggle.setAttribute("aria-pressed", String(visible));
  passwordToggle.setAttribute("aria-label", visible ? "비밀번호 숨기기" : "비밀번호 표시");
});
// 인증이나 저장 없이 미리보기 안내만 표시합니다. 입력값은 전송하지 않습니다.
form.addEventListener("submit", (event) => {
  event.preventDefault();
  document.querySelector("#login-preview-note").hidden = false;
});
