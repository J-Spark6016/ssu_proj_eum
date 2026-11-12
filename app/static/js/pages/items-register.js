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

  form.addEventListener("submit", (event) => event.preventDefault());
  previewButton.addEventListener("click", () => {
    // 화면 확인용 이동. 등록 API 연동 시 이 핸들러를 API 성공 후 이동으로 교체합니다.
    window.location.assign(previewButton.dataset.completeUrl);
  });
})();
