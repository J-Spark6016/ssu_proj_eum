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
  const editId = new URLSearchParams(location.search).get('edit');
  const submitLabel = editId ? '변경 내용 저장' : previewButton.textContent;
  const reportType = form.id === "lost-item-form" ? "lost" : "found";
  let pendingSubmission = null;
  let pending = false;
  let revision;

  // 이미 등록된 지역을 제안하며, 처음 등록하는 지역도 직접 입력할 수 있습니다.
  const districts = form.querySelector('#district-options');
  EumItems.filters().then((result) => {
    if (!result.ok) return;
    const update = () => {
      const names = result.regions[form.elements.province.value] || [];
      districts.replaceChildren(...names.map((name) => new Option(name, name)));
    };
    form.elements.province.addEventListener('change', update);
    form.addEventListener('eum:location-loaded', update);
    update();
  });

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
    loginLink.href = `../auth/login.html?next=${encodeURIComponent(location.pathname + location.search)}`;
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
      if (file) transfer.items.add(file);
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

  function appendPreview(file, url) {
    const item = document.createElement("li");
    const image = document.createElement("img");
    const remove = document.createElement("button");
    const entry = { file, image, remove, url };
    image.src = url;
    remove.type = "button";
    remove.textContent = "제거";
    remove.addEventListener("click", () => {
      selected.splice(selected.indexOf(entry), 1);
      if (file) URL.revokeObjectURL(url);
      item.remove();
      showPhotoError("");
      syncPhotos();
      addButton.focus();
    });
    item.append(image, remove);
    previews.append(item);
    selected.push(entry);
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
      appendPreview(file, URL.createObjectURL(file));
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

  async function loadEdit() {
    document.querySelector('h1').textContent = reportType === 'found' ? '습득물 수정' : '분실물 수정';
    form.inert = true;
    previewButton.disabled = true;
    previewButton.textContent = '물품 정보를 불러오는 중…';
    const response = /^[1-9]\d*$/.test(editId) ? await EumItems.editable(editId) : null;
    form.inert = false;
    previewButton.textContent = submitLabel;
    if (!response?.ok || response.item.reportType !== reportType) {
      showRegistrationError(response?.message || '수정할 물품을 찾을 수 없어요.');
      if (response?.code === 'NOT_LOGGED_IN') showLogin();
      return;
    }
    const { fields, photoUrls } = response.item;
    revision = response.item.revision;
    for (const [name, value] of Object.entries(fields)) {
      const input = form.elements.namedItem(name);
      if (input) input.value = value ?? '';
    }
    form.dispatchEvent(new Event('eum:location-loaded'));
    description.dispatchEvent(new Event('input'));
    form.querySelectorAll('input[type="date"], input[type="time"]').forEach((field) => field.dispatchEvent(new Event('input')));
    photoUrls.forEach((url) => appendPreview(null, url));
    syncPhotos();
    form.querySelector('.register-actions a').href = EumItems.detailUrl(editId);
    previewButton.disabled = false;
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (pending || (editId && !revision) || !form.reportValidity()) return;
    errorBox.hidden = true;
    loginLink.hidden = true;
    pending = true;
    previewButton.disabled = true;
    previewButton.textContent = editId ? '저장 중…' : '등록 중…';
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
      if (editId) {
        data.set('revision', revision);
        selected.filter(({ file }) => !file).forEach(({ url }) => data.append('retained-photo', url));
      } else {
        data.set("submission-user", String(auth.user.id));
        data.set("submission-key", await requestKey(data));
        await window.EumItemLocation?.fillCoordinates(data);
      }
      const result = editId ? await EumItems.edit(editId, data) : await EumItems.register(data);
      if (!result.ok) {
        showRegistrationError(result.message, result.field);
        if (result.code === "NOT_LOGGED_IN") showLogin();
        return;
      }
      if (editId) { location.assign(EumItems.detailUrl(editId)); return; }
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
  if (editId) loadEdit();
})();
