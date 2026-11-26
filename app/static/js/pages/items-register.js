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
  const errorBox = document.querySelector("#registration-error");
  const loginLink = document.querySelector("#registration-login");
  const submitLabel = previewButton.textContent;
  const reportType = form.id === "lost-item-form" ? "lost" : "found";
  let pendingSubmission = null;
  let pending = false;

  // 재시도에는 같은 키를 사용합니다. 입력 원문 대신 해시만 세션 저장소에 둡니다.
  async function requestKey(data) {
    const snapshot = [...data.entries()].filter(([name]) => name !== "photos");
    snapshot.push(["photos", await Promise.all(selected.map(async ({ file }) => {
      const hash = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
      return [...new Uint8Array(hash)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
    }))]);
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(JSON.stringify(snapshot)));
    const fingerprint = [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
    const storageKey = `eum.itemSubmission.${reportType}`;
    if (pendingSubmission?.fingerprint === fingerprint) return pendingSubmission.key;
    try {
      const saved = JSON.parse(sessionStorage.getItem(storageKey));
      if (saved?.fingerprint === fingerprint) return saved.key;
    } catch { /* 저장소 접근 불가 시 메모리에서 재시도 키를 유지합니다. */ }
    pendingSubmission = { fingerprint, key: crypto.randomUUID() };
    try { sessionStorage.setItem(storageKey, JSON.stringify(pendingSubmission)); } catch { /* 저장소 접근 불가 */ }
    return pendingSubmission.key;
  }

  // 상세 장소를 Google 지도 좌표로 바꿉니다(지도 핀·이동 경로 매칭용).
  // 키가 없거나 Geocoding API가 꺼져 있거나 6초 안에 답이 없으면 좌표 없이 등록합니다.
  let mapsReady = null;
  function loadMaps() {
    const key = window.EUM_CONFIG && window.EUM_CONFIG.GOOGLE_MAPS_API_KEY;
    if (!key) return Promise.reject(new Error("NO_KEY"));
    if (window.google?.maps?.Geocoder) return Promise.resolve();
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

  async function geocode(data) {
    const place = (data.get(`${reportType}-place`) || "").trim();
    if (!place) return null;
    const address = `${data.get("province")} ${data.get("district")} ${place}`;
    const lookup = (async () => {
      await loadMaps();
      const { results } = await new google.maps.Geocoder().geocode({ address, region: "KR" });
      const location = results[0]?.geometry.location;
      return location ? { lat: location.lat(), lng: location.lng() } : null;
    })().catch(() => null);
    return Promise.race([lookup, new Promise((resolve) => setTimeout(resolve, 6000, null))]);
  }

  function showRegistrationError(message, field) {
    errorBox.textContent = message;
    errorBox.hidden = false;
    const input = field ? form.elements.namedItem(field) : null;
    if (input instanceof HTMLElement) {
      input.setAttribute("aria-invalid", "true");
      input.focus();
    } else {
      errorBox.focus();
    }
  }

  function showLogin() {
    loginLink.href = `../auth/login.html?next=${encodeURIComponent(location.pathname)}`;
    loginLink.hidden = false;
  }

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

  form.addEventListener("input", (event) => {
    event.target.removeAttribute("aria-invalid");
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (pending || !form.reportValidity()) return;
    errorBox.hidden = true;
    loginLink.hidden = true;
    pending = true;
    previewButton.disabled = true;
    previewButton.textContent = "등록 중…";
    form.setAttribute("aria-busy", "true");
    try {
      const auth = await EumAuth.me();
      if (!auth.ok) {
        showRegistrationError(auth.message || "로그인 상태를 확인하지 못했어요.");
        if (auth.code === "NOT_LOGGED_IN") showLogin();
        return;
      }
      const data = new FormData(form);
      data.set("report-type", reportType);
      // 회원이 바뀌면 새로운 요청으로 취급합니다.
      data.set("submission-user", String(auth.user.id));
      data.set("submission-key", await requestKey(data));
      // 좌표는 요청 키를 만든 뒤에 붙입니다. (좌표 변환 결과가 달라도 같은 요청으로 취급)
      const point = await geocode(data);
      if (point) {
        data.set("lat", point.lat);
        data.set("lng", point.lng);
      }
      const result = await EumItems.register(data);
      if (!result.ok) {
        showRegistrationError(result.message, result.field);
        if (result.code === "NOT_LOGGED_IN") showLogin();
        return;
      }
      try { sessionStorage.removeItem(`eum.itemSubmission.${reportType}`); } catch { /* 저장소 접근 불가 */ }
      location.assign(`${previewButton.dataset.completeUrl}?id=${encodeURIComponent(result.item.id)}`);
    } catch {
      showRegistrationError("등록 요청을 처리하지 못했어요. 같은 화면에서 다시 시도해 주세요.");
    } finally {
      pending = false;
      previewButton.disabled = false;
      previewButton.textContent = submitLabel;
      form.removeAttribute("aria-busy");
    }
  });
})();
