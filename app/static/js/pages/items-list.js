// 분실물 목록 관리
function appendLostItem(item) {
  // #item-template은 반복할 li 원본, [data-item-list]는 li를 추가할 ul
  const list = document.querySelector('[data-item-list]');
  const card = document.querySelector('#item-template').content.cloneNode(true);

  // data-field 이름: name 물품명, category 종류, foundPlace 습득 장소,
  // owner 분실자명, storagePlace 보관 장소, foundDate 습득일, photo 사진
  for (const field of card.querySelectorAll('[data-field]:not(img)')) {
    field.textContent = item[field.dataset.field] ?? '';
  }
  const photo = card.querySelector('[data-field="photo"]');
  if (item.photo) {
    photo.addEventListener('error', () => { photo.hidden = true; }, { once: true });
    photo.alt = item.name ?? '';
    photo.src = item.photo;
    photo.hidden = false;
  }
  list.append(card);
  setItemResultsState('success');
}

// list.html 관리
// 요청 시작/실패는 loading/error, 성공은 현재 ul의 항목 수로 결정
function setItemResultsState(state) {
  const results = document.querySelector('[data-item-results]');
  const count = results.querySelector('[data-item-list]').childElementCount;
  results.dataset.state = state === 'success' ? (count ? 'list' : 'empty') : state;
  results.querySelector('[data-item-count]').textContent = count;
  results.querySelector('[data-item-empty]').hidden = results.dataset.state !== 'empty';
  updateItemApplyButton();
}

// 날짜 입력 오류 표시 (시작일이 종료일보다 늦음)
function setItemDateError(visible) {
  document.querySelector('#date-range-error').hidden = !visible;
  for (const input of document.querySelectorAll('#item-filters input[type="date"]')) {
    input.setAttribute('aria-invalid', String(visible));
  }
  updateItemApplyButton();
}

// 분실물 조건 적용 버튼 관리
function updateItemApplyButton() {
  const loading = document.querySelector('[data-item-results]').dataset.state === 'loading';
  const dateError = !document.querySelector('#date-range-error').hidden;
  document.querySelector('#item-filters .button').disabled = loading || dateError;
}

