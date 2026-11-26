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

  // ── 지도에서 위치 직접 선택 ──
  // 지도를 눌러 핀을 꽂으면 그 좌표를 그대로 등록합니다. (상세 장소 글자로 좌표를 추정하는 것보다 우선)
  // 주소 변환(Geocoding)이 되면 비어 있는 시·도 / 시·군·구 / 상세 장소 칸도 채워 줍니다.
  const DEFAULT_CENTER = { lat: 37.5124, lng: 126.9393 }; // 서울 동작구
  const pickerToggle = document.querySelector("#map-picker-toggle");
  const picker = document.querySelector("#map-picker");
  const pickerCanvas = document.querySelector("#map-picker-canvas");
  const pickerStatus = document.querySelector("#map-picker-status");
  const pickerClear = document.querySelector("#map-picker-clear");
  const placeInput = form.elements.namedItem(`${reportType}-place`);
  let pickedPoint = null;   // { lat, lng } — 사용자가 지도에서 찍은 위치
  let pickerMap = null;
  let pickerMarker = null;
  let autoPlace = null;     // 지도로 자동 입력한 상세 장소(사용자가 고치지 않았으면 다시 찍을 때 갱신)

  // Google 주소의 시·도 표기를 화면의 선택지 표기로 맞춥니다.
  const PROVINCE_ALIASES = {
    "서울": "서울특별시", "부산": "부산광역시", "대구": "대구광역시", "인천": "인천광역시",
    "광주": "광주광역시", "대전": "대전광역시", "울산": "울산광역시", "세종": "세종특별자치시",
    "세종시": "세종특별자치시", "경기": "경기도", "강원도": "강원특별자치도", "강원": "강원특별자치도",
    "충북": "충청북도", "충남": "충청남도", "전라북도": "전북특별자치도", "전북": "전북특별자치도",
    "전남": "전라남도", "경북": "경상북도", "경남": "경상남도", "제주도": "제주특별자치도", "제주": "제주특별자치도",
  };

  function setPickerStatus(message) {
    if (pickerStatus) pickerStatus.textContent = message;
  }

  function fillIfEmpty(name, value) {
    const field = form.elements.namedItem(name);
    if (!field || !value || field.value) return;
    if (field instanceof HTMLSelectElement) {
      const option = [...field.options].find((o) => !o.disabled && (o.value || o.text) === value);
      if (!option) return;
      field.value = option.value || option.text;
    } else {
      field.value = value;
    }
    field.removeAttribute("aria-invalid");
    field.dispatchEvent(new Event("change", { bubbles: true }));
  }

  async function describePoint(point) {
    const { results } = await new google.maps.Geocoder().geocode({ location: point, language: "ko", region: "KR" });
    const best = results && results[0];
    if (!best) return null;
    const part = (type) => best.address_components.find((c) => c.types.includes(type))?.long_name || "";
    const level1 = part("administrative_area_level_1");
    const locality = part("locality");
    const sub = part("sublocality_level_1");
    const district = [locality && locality !== level1 ? locality : "", sub].filter(Boolean).join(" ");
    return {
      province: PROVINCE_ALIASES[level1] || level1,
      district,
      address: best.formatted_address.replace(/^대한민국\s*/, ""),
    };
  }

  async function pick(point, { pan = false } = {}) {
    pickedPoint = { lat: point.lat(), lng: point.lng() };
    if (!pickerMarker) {
      pickerMarker = new google.maps.Marker({ map: pickerMap, draggable: true, title: "선택한 위치" });
      pickerMarker.addListener("dragend", (event) => pick(event.latLng));
    }
    pickerMarker.setPosition(point);
    if (pan) pickerMap.panTo(point);
    pickerClear.hidden = false;
    setPickerStatus("위치를 선택했어요. 주소를 확인하는 중…");
    const current = pickedPoint;
    let info = null;
    try { info = await describePoint(point); } catch { /* Geocoding API가 꺼져 있어도 좌표는 저장합니다. */ }
    if (pickedPoint !== current) return; // 그 사이에 다른 곳을 찍었으면 무시
    if (info) {
      fillIfEmpty("province", info.province);
      fillIfEmpty("district", info.district);
      if (placeInput && (!placeInput.value || placeInput.value === autoPlace)) {
        placeInput.value = autoPlace = info.address;
        placeInput.removeAttribute("aria-invalid");
      }
      setPickerStatus(`선택한 위치: ${info.address}`);
    } else {
      setPickerStatus(`선택한 위치: 위도 ${pickedPoint.lat.toFixed(5)}, 경도 ${pickedPoint.lng.toFixed(5)}`);
    }
  }

  function clearPick() {
    pickedPoint = null;
    if (pickerMarker) pickerMarker.setMap(null);
    pickerMarker = null;
    if (placeInput && placeInput.value === autoPlace) placeInput.value = "";
    autoPlace = null;
    pickerClear.hidden = true;
    setPickerStatus("지도를 눌러 위치를 찍어 주세요. 핀은 끌어서 옮길 수 있어요.");
  }

  async function openPicker() {
    if (pickerMap) return;
    setPickerStatus("지도를 불러오는 중…");
    window.gm_authFailure = () => setPickerStatus("지도를 불러오지 못했어요. 상세 장소를 글자로 입력해 주세요.");
    try {
      await loadMaps();
      // loading=async로 불러오면 Map·Marker·Geocoder를 따로 불러와야 합니다.
      if (google.maps.importLibrary) {
        await Promise.all(["maps", "marker", "geocoding"].map((name) => google.maps.importLibrary(name)));
      }
    } catch {
      setPickerStatus("지도를 불러오지 못했어요. 상세 장소를 글자로 입력해 주세요.");
      return;
    }
    pickerMap = new google.maps.Map(pickerCanvas, {
      center: DEFAULT_CENTER,
      zoom: 16,
      colorScheme: document.documentElement.getAttribute("data-theme") === "dark" ? "DARK" : "LIGHT",
      mapTypeControl: false,
      streetViewControl: false,
      fullscreenControl: false,
      clickableIcons: false,
      gestureHandling: "greedy",
    });
    pickerMap.addListener("click", (event) => pick(event.latLng));
    setPickerStatus("지도를 눌러 위치를 찍어 주세요. 핀은 끌어서 옮길 수 있어요.");
    // 내 위치를 알 수 있으면 그 근처에서 시작합니다. (아직 아무 곳도 찍지 않았을 때만)
    navigator.geolocation?.getCurrentPosition(
      (pos) => { if (!pickedPoint) pickerMap.setCenter({ lat: pos.coords.latitude, lng: pos.coords.longitude }); },
      () => {},
      { timeout: 8000, maximumAge: 60000 },
    );
  }

  if (pickerToggle && picker) {
    const label = pickerToggle.querySelector("[data-map-picker-label]");
    pickerToggle.addEventListener("click", () => {
      const open = picker.hidden;
      picker.hidden = !open;
      pickerToggle.setAttribute("aria-expanded", String(open));
      if (label) label.textContent = open ? "지도 닫기" : (pickedPoint ? "선택한 위치 수정" : "지도에서 선택");
      if (open) openPicker();
    });
    pickerClear.addEventListener("click", clearPick);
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
      // 지도에서 직접 찍은 위치가 있으면 그것을, 없으면 상세 장소 글자로 좌표를 찾습니다.
      const point = pickedPoint || await geocode(data);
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
