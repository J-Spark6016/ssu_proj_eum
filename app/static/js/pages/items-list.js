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
  // type: lost/분실물 또는 found/습득물. 기존 데이터처럼 생략하면 습득물로 표시합니다.
  // 분실물은 lostDate/ lostPlace를 사용하며 기존 foundDate/ storagePlace도 받습니다.
  const lost = item.type === 'lost' || item.type === '분실물';
  card.querySelector('.item-card').dataset.itemType = lost ? 'lost' : 'found';
  card.querySelector('[data-field="type"]').textContent = lost ? '분실물' : '습득물';
  card.querySelector('[data-date-label]').textContent = lost ? '분실일' : '습득일';
  card.querySelector('[data-place-label]').textContent = lost ? '분실 장소' : '보관 장소';
  if (lost) {
    card.querySelector('[data-field="foundDate"]').textContent = item.lostDate ?? item.foundDate ?? '';
    card.querySelector('[data-field="storagePlace"]').textContent = item.lostPlace ?? item.storagePlace ?? '';
    card.querySelector('.item-found-place').hidden = true;
  }
  // [data-item-detail]에 상세 화면 연결을 붙이고, data-item-id로 항목을 식별할 수 있습니다.
  card.querySelector('[data-item-detail]').dataset.itemId = item.id ?? '';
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



// [data-filter="province"/"district"/"category"]의 option은 담당자가 데이터로 채웁니다.
// [data-filter-apply]와 [data-item-retry]에 검색 및 재요청 동작을 연결합니다.
// 초기화는 입력값과 날짜 오류 표시를 함께 초기화합니다.
document.querySelector('#item-filters').addEventListener('reset', () => {
  setItemDateError(false);
});
