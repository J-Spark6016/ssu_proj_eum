/*
 * 헤더 계정 영역. 로그인 상태면 "로그인 / 회원가입"을 "닉네임님 / 로그아웃"으로 바꿉니다.
 * 모든 페이지에서 api/auth.js 다음에 불러옵니다.
 */
(() => {
  const nav = document.querySelector(".account-nav");
  if (!nav || !window.EumAuth) return;

  function renderLoggedIn(user) {
    const name = document.createElement("a");
    name.className = "account-user";
    name.href = "../mypage/index.html";
    name.setAttribute("aria-label", "마이페이지");
    name.textContent = `${user.nickname}님`; // textContent: 닉네임에 HTML이 들어 있어도 그대로 글자로만 표시

    const logout = document.createElement("button");
    logout.type = "button";
    logout.className = "button account-logout";
    logout.textContent = "로그아웃";
    logout.addEventListener("click", async () => {
      logout.disabled = true;
      await EumAuth.logout();
      location.reload();
    });

    const themeToggle = nav.querySelector("[data-theme-toggle]");
    nav.replaceChildren(...(themeToggle ? [themeToggle] : []), name, logout);
  }

  EumAuth.me().then((result) => {
    if (result.ok) renderLoggedIn(result.user);
  });
})();
