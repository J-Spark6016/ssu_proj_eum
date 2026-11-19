// 등록 완료 화면: 방금 등록한 물건(items-register.js가 sessionStorage에 남긴 값)을 보여 줍니다.
// 새로고침하거나 주소로 바로 들어오면 값이 없으므로 안내 문구만 보입니다.
(() => {
  const section = document.querySelector("#registration-result");
  if (!section) return;
  let saved = null;
  try {
    saved = JSON.parse(sessionStorage.getItem("eum:lastRegistration") || "null");
    sessionStorage.removeItem("eum:lastRegistration");
  } catch {
    return;
  }
  if (!saved || !saved.registrationNumber) return;

  section.querySelector("#registered-item-name").textContent = saved.title;
  section.querySelector("#registration-number").textContent = `등록 번호 ${saved.registrationNumber}`;
  const photo = section.querySelector("#registered-photo");
  // 같은 사이트의 사진 주소(/api/items/photos/...)만 사용합니다.
  if (typeof saved.photoUrl === "string" && saved.photoUrl.startsWith("/api/items/photos/")) {
    photo.addEventListener("error", () => { photo.hidden = true; }, { once: true });
    photo.src = saved.photoUrl;
    photo.hidden = false;
  }
  section.hidden = false;
})();
