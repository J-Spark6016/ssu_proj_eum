(() => {
  const result = document.querySelector("#registration-result");
  const name = document.querySelector("#registered-item-name");
  const number = document.querySelector("#registration-number");
  const photo = document.querySelector("#registered-photo");
  const id = new URLSearchParams(location.search).get("id");
  const heading = document.querySelector("h1");
  const intro = document.querySelector(".register-complete-heading p");

  async function load() {
    const response = id && /^\d+$/.test(id) ? await EumItems.registration(id) : null;
    if (!response?.ok || !response.item) {
      heading.textContent = "등록 정보를 확인해 주세요";
      intro.textContent = response?.message || "로그인 후 등록 화면에서 저장을 완료해 주세요.";
      return;
    }
    const item = response.item;
    document.querySelector('[data-registered-detail]').href = EumItems.detailUrl(item.id);
    heading.textContent = item.reportType === "found" ? "습득물이 등록되었어요" : "분실물 등록이 완료되었어요";
    intro.textContent = "입력한 정보가 저장되었습니다. 등록 번호와 물건 정보를 확인해 주세요.";
    name.textContent = item.title;
    number.textContent = `등록 번호 #${item.id} · ${item.occurredDate}`;
    if (item.photoUrls.length) {
      photo.src = item.photoUrls[0];
      photo.hidden = false;
    }
    result.hidden = false;
  }
  load();
})();
