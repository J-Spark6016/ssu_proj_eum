(() => {
  const form = document.querySelector("#found-item-form, #lost-item-form");
  const photos = document.querySelector("#photos");
  const photoZone = document.querySelector("#photo-zone");
  const addButton = document.querySelector("#photo-add");
  const previews = document.querySelector("#photo-previews");
  const photoCount = document.querySelector("#photo-count");
  const photoError = document.querySelector("#photo-error");
  const description = document.querySelector("#description");
  const descriptionCount = document.querySelector("#description-count");
  const previewButton = document.querySelector("#register-preview");
  const selected = [];
  const maxPhotos = 5;

  for (const field of form.querySelectorAll('input[type="date"], input[type="time"]')) {
    const updateEmptyState = () => field.classList.toggle("is-empty", !field.value);
    field.addEventListener("input", updateEmptyState);
    field.addEventListener("change", updateEmptyState);
    window.addEventListener("pageshow", updateEmptyState);
    updateEmptyState();
  }

  function syncPhotos() {
    const transfer = new DataTransfer();
    for (const { file } of selected) {
      transfer.items.add(file);
    }
    photos.files = transfer.files;
    previews.hidden = selected.length === 0;
    photoCount.textContent = `${selected.length} / ${maxPhotos}장`;
    selected.forEach(({ image, remove }, index) => {
      image.alt = index === 0 ? "대표 사진 미리보기" : `사진 ${index + 1} 미리보기`;
      remove.setAttribute("aria-label", `사진 ${index + 1} 제거`);
    });
  }

  function showPhotoError(message) {
    photoError.textContent = message;
    photoError.hidden = !message;
  }

  function addPhotos(files) {
    const errors = new Set();
    for (const file of files) {
      if (!["image/jpeg", "image/png"].includes(file.type) || file.size > 10 * 1024 * 1024) {
        errors.add("10MB 이하의 JPG 또는 PNG 사진을 선택해 주세요.");
        continue;
      }
      if (selected.length >= maxPhotos) {
        errors.add("사진은 최대 5장까지 추가할 수 있어요.");
        break;
      }
      const item = document.createElement("li");
      const image = document.createElement("img");
      const remove = document.createElement("button");
      const url = URL.createObjectURL(file);
      const entry = { file, image, remove, url };
      image.src = url;
      remove.type = "button";
      remove.textContent = "제거";
      remove.addEventListener("click", () => {
        selected.splice(selected.indexOf(entry), 1);
        URL.revokeObjectURL(url);
        item.remove();
        showPhotoError("");
        syncPhotos();
        addButton.focus();
      });
      item.append(image, remove);
      previews.append(item);
      selected.push(entry);
    }
    showPhotoError([...errors].join(" "));
    syncPhotos();
  }

  addButton.addEventListener("click", () => photos.click());
  photos.addEventListener("change", () => addPhotos(Array.from(photos.files)));
  photoZone.addEventListener("dragover", (event) => {
    event.preventDefault();
    photoZone.classList.add("is-dragging");
  });
  photoZone.addEventListener("dragleave", (event) => {
    if (!photoZone.contains(event.relatedTarget)) {
      photoZone.classList.remove("is-dragging");
    }
  });
  photoZone.addEventListener("drop", (event) => {
    event.preventDefault();
    photoZone.classList.remove("is-dragging");
    addPhotos(Array.from(event.dataTransfer.files));
  });

  description.addEventListener("input", () => {
    descriptionCount.textContent = `${description.value.length.toLocaleString("ko-KR")} / 1,000`;
  });

  // ── 등록 (API: EumItems.registerFound / registerLost, 서버: app/routes/items.py) ──────────
  const isLost = form.id === "lost-item-form";
  const dateField = form.querySelector(isLost ? "#lost-date" : "#found-date");
  const placeField = form.querySelector(isLost ? "#lost-place" : "#found-place");
  const submitLabel = previewButton.textContent;
  const formError = document.createElement("p");
  formError.className = "register-error register-form-error";
  formError.setAttribute("role", "alert");
  formError.hidden = true;
  previewButton.closest(".register-bottom").querySelector(".register-actions").before(formError);
  let submitting = false;
  let loggedIn = null; // null: 아직 모름

  // 미래 날짜는 고를 수 없게 합니다. (한국 시간 기준 오늘)
  dateField.max = new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10);

  function loginUrl() {
    return `../auth/login.html?next=${encodeURIComponent(location.pathname)}`;
  }

  function showFormError(message, withLogin = false) {
    formError.replaceChildren(message);
    if (withLogin) {
      const link = document.createElement("a");
      link.href = loginUrl();
      link.textContent = "로그인하러 가기";
      formError.append(" ", link);
    }
    formError.hidden = false;
  }

  // 등록은 로그인이 필요합니다. 다 입력한 뒤에 알게 되지 않도록 처음에 안내합니다.
  if (window.EumAuth && EumAuth.mode === "server") {
    EumAuth.me().then((result) => {
      loggedIn = result.ok;
      if (!result.ok && result.code === "NOT_LOGGED_IN") {
        const notice = document.createElement("p");
        notice.className = "register-login-notice";
        notice.setAttribute("role", "status");
        const link = document.createElement("a");
        link.href = loginUrl();
        link.textContent = "로그인";
        notice.append("등록하려면 ", link, "이 필요해요. 로그인한 뒤 다시 이 화면으로 돌아옵니다.");
        form.before(notice);
      }
    });
  }

  // 화면의 오류 문구(#<id>-error)를 씁니다. 서버가 준 문구가 있으면 그 문구로 바꿔 보여 줍니다.
  function errorElement(id) {
    const element = document.getElementById(`${id}-error`);
    if (element && !("defaultText" in element.dataset)) element.dataset.defaultText = element.textContent;
    return element;
  }

  function markInvalid(control, message) {
    if (control.id === "photos") {
      showPhotoError(message);
      return addButton;
    }
    const error = errorElement(control.id);
    if (!error) {
      showFormError(message || "입력 내용을 확인해 주세요.");
      return control;
    }
    error.textContent = message || error.dataset.defaultText;
    error.hidden = false;
    control.setAttribute("aria-invalid", "true");
    return control;
  }

  function clearInvalid(control) {
    control.removeAttribute("aria-invalid");
    const error = control.id && document.getElementById(`${control.id}-error`);
    if (error) error.hidden = true;
  }

  for (const control of form.querySelectorAll("input, select, textarea")) {
    if (control.id === "photos") continue;
    control.addEventListener(control.matches("select, [type=checkbox], [type=radio], [type=date], [type=time]") ? "change" : "input",
      () => clearInvalid(control));
  }

  const PHONE = /^01[016789]\d{7,8}$/;

  // 브라우저 기본 검사(required, type=email 등)와 휴대전화 번호 형식을 확인합니다. 잘못된 첫 칸으로 이동합니다.
  function validate() {
    let first = null;
    for (const control of form.querySelectorAll("input:not([type=file]), select, textarea")) {
      let message = "";
      if (control.id === "contact-phone" && control.value.trim() && !PHONE.test(control.value.replace(/[\s-]/g, ""))) {
        message = "휴대전화 번호를 확인해 주세요. (예: 010-1234-5678)";
      } else if (control.id === dateField.id && control.value && control.value > dateField.max) {
        message = "미래 날짜는 선택할 수 없어요.";
      } else if (control.checkValidity() || !control.willValidate) {
        continue;
      }
      if (control.type === "radio") continue; // 라디오는 기본값이 선택되어 있습니다.
      const target = markInvalid(control, message);
      first = first || target;
    }
    if (first) first.focus();
    return !first;
  }

  // 사진을 긴 변 1280px JPEG로 줄입니다. 업로드가 빨라지고, 사진에 든 위치(GPS) 등 메타데이터도 지워집니다.
  async function shrinkPhoto(entry) {
    const image = new Image();
    image.src = entry.url;
    await image.decode();
    const scale = Math.min(1, 1280 / Math.max(image.naturalWidth, image.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(image.naturalWidth * scale);
    canvas.height = Math.round(image.naturalHeight * scale);
    const context = canvas.getContext("2d");
    context.fillStyle = "#fff"; // PNG의 투명한 부분이 검게 나오지 않도록
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    for (const quality of [0.85, 0.7, 0.5]) {
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
      if (blob && blob.size <= 1.5 * 1024 * 1024) return blob;
    }
    throw new Error("PHOTO_TOO_LARGE");
  }

  // 상세 장소를 Google 지도 좌표로 바꿉니다. 키가 없거나 실패하면 좌표 없이 등록합니다(지도 핀만 빠짐).
  let mapsReady = null;
  function loadMaps() {
    const key = window.EUM_CONFIG && window.EUM_CONFIG.GOOGLE_MAPS_API_KEY;
    if (!key) return Promise.reject(new Error("NO_KEY"));
    if (window.google && google.maps && google.maps.Geocoder) return Promise.resolve();
    if (!mapsReady) {
      mapsReady = new Promise((resolve, reject) => {
        window.initEumRegisterMaps = resolve;
        const script = document.createElement("script");
        script.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}` +
          "&language=ko&region=KR&loading=async&callback=initEumRegisterMaps";
        script.async = true;
        script.onerror = () => { mapsReady = null; reject(new Error("LOAD_FAILED")); };
        document.head.append(script);
      });
    }
    return mapsReady;
  }

  async function geocode(address) {
    const timeout = new Promise((resolve) => setTimeout(resolve, 6000, null));
    const lookup = (async () => {
      await loadMaps();
      const { results } = await new google.maps.Geocoder().geocode({ address, region: "KR" });
      const location = results[0] && results[0].geometry.location;
      return location ? { lat: location.lat(), lng: location.lng() } : null;
    })().catch(() => null);
    return Promise.race([lookup, timeout]);
  }

  async function submit() {
    if (submitting) return;
    formError.hidden = true;
    if (!validate()) return;
    if (loggedIn === false) {
      showFormError("로그인 후 등록할 수 있어요.", true);
      return;
    }
    submitting = true;
    previewButton.disabled = true;
    previewButton.textContent = "등록하는 중…";
    try {
      const data = new FormData(form);
      data.delete("photos");
      try {
        for (const entry of selected) data.append("photos", await shrinkPhoto(entry), "photo.jpg");
      } catch {
        markInvalid(photos, "사진을 처리하지 못했어요. 다른 사진으로 바꿔 주세요.");
        addButton.focus();
        return;
      }
      const place = placeField.value.trim();
      if (place) {
        const point = await geocode(`${data.get("province")} ${data.get("district")} ${place}`);
        if (point) {
          data.set("lat", point.lat);
          data.set("lng", point.lng);
        }
      }

      const result = await (isLost ? EumItems.registerLost(data) : EumItems.registerFound(data));
      if (result.ok) {
        try {
          sessionStorage.setItem("eum:lastRegistration", JSON.stringify({
            type: isLost ? "lost" : "found",
            title: result.item.title,
            registrationNumber: result.item.registrationNumber,
            photoUrl: result.item.photoUrl,
          }));
        } catch { /* 저장소를 못 써도 완료 화면은 열립니다. */ }
        window.location.assign(previewButton.dataset.completeUrl);
        return;
      }
      if (result.code === "NOT_LOGGED_IN") {
        showFormError(result.message, true);
      } else if (result.field && document.getElementById(result.field)) {
        const target = markInvalid(document.getElementById(result.field), result.message);
        target.focus();
      } else {
        showFormError(result.message);
      }
    } finally {
      submitting = false;
      previewButton.disabled = false;
      previewButton.textContent = submitLabel;
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    submit();
  });
  previewButton.addEventListener("click", submit);
})();
