const form = document.querySelector(".login-form");
const password = document.querySelector("#login-password");
const passwordToggle = document.querySelector(".password-toggle");
passwordToggle.addEventListener("click", () => {
  const visible = password.type === "password";
  password.type = visible ? "text" : "password";
  passwordToggle.querySelector("img").src = visible
    ? "../../static/icons/eye.svg" : "../../static/icons/login-eye-off.svg";
  passwordToggle.setAttribute("aria-pressed", String(visible));
  passwordToggle.setAttribute("aria-label", visible ? "비밀번호 숨기기" : "비밀번호 표시");
});
form.addEventListener("submit", (event) => {
  event.preventDefault();
  // TODO: 로그인 API 연동. 실제 오류 응답 시 아래 hidden을 해제하고 입력란에 aria-invalid, aria-describedby를 설정합니다.
  // document.querySelector("#login-error-example").hidden = false;
  // TODO: 로그인 성공 시 홈 화면으로 이동합니다.
});
