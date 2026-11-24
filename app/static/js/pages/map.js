// 지도 화면 전용 UI. API 호출, 위치 권한 요청, 좌표 계산, 저장은 수행하지 않습니다.
(() => {
  const page = document.querySelector('.map-page');
  const list = page.querySelector('[data-item-list]');
  const results = page.querySelector('[data-item-results]');
  const panel = page.querySelector('[data-map-detail]');
  const markers = page.querySelector('[data-map-markers]');
  const form = page.querySelector('#map-filters');
  const items = new Map();
  let selectedId = null;
  let selectionTrigger = null;

  function emit(name, detail) {
    page.dispatchEvent(new CustomEvent(name, { bubbles: true, detail }));
  }
  function fillFields(root, item) {
    const lost = item.type === 'lost' || item.type === '분실물';
    const fields = { ...item, status: item.status ?? (lost ? '분실물' : '보관 중'),
      storagePlace: lost ? (item.lostPlace ?? item.storagePlace) : (item.storagePlace ?? item.foundPlace),
      foundDate: lost ? (item.lostDate ?? item.foundDate) : item.foundDate };
    root.querySelectorAll('[data-field]:not(img)').forEach(node => {
      node.textContent = fields[node.dataset.field] ?? '';
      if (node.dataset.field === 'name') node.title = fields.name ?? '';
    });
    root.querySelectorAll('[data-date-label]').forEach(node => { node.textContent = lost ? '분실일' : '습득일'; });
  }
  // 기존 목록의 항목 개수 → empty/list 상태 전환 방식을 재사용합니다.
  function setResultsState() {
    const count = list.childElementCount;
    results.dataset.state = count ? 'list' : 'empty';
    results.querySelector('[data-item-count]').textContent = count;
    results.querySelector('[data-item-empty]').hidden = count > 0;
  }
  function closeSelection(restoreFocus = false) {
    selectedId = null;
    panel.hidden = true;
    delete panel.dataset.itemId;
    page.querySelectorAll('[data-item-select], .map-marker').forEach(node => node.setAttribute('aria-pressed', 'false'));
    if (restoreFocus && selectionTrigger?.isConnected) selectionTrigger.focus({ preventScroll: true });
    emit('eum:map-selection', { id: null });
  }
  // SDK 마커 클릭 시 같은 ID로 eumMapUI.selectItem(id)를 호출합니다.
  function selectItem(id, trigger) {
    id = String(id);
    if (!items.has(id)) return false;
    selectedId = id;
    selectionTrigger = trigger ?? [...list.children].find(node => node.dataset.itemId === id)?.querySelector('button');
    fillFields(panel, items.get(id));
    panel.dataset.itemId = id;
    panel.querySelector('[data-item-detail]').dataset.itemId = id;
    panel.hidden = false;
    page.querySelectorAll('[data-item-select], .map-marker').forEach(node => {
      node.setAttribute('aria-pressed', String(node.dataset.itemId === id));
    });
    // 선택된 목록 항목만 목록의 가로 스크롤 안에서 드러냅니다. 페이지 위치는 바꾸지 않습니다.
    const card = [...list.children].find(node => node.dataset.itemId === id);
    if (card) {
      const box = card.getBoundingClientRect(), viewport = list.getBoundingClientRect();
      if (box.left < viewport.left) list.scrollLeft -= viewport.left - box.left;
      else if (box.right > viewport.right) list.scrollLeft += box.right - viewport.right;
    }
    emit('eum:map-selection', { id });
    return true;
  }
  // item: {id, name, category, photo?, type?, status?, storagePlace?, foundPlace?, foundDate?, lostPlace?, lostDate?}
  // ID는 필수이며 중복 ID는 기존 카드를 갱신합니다. 검증용 초기 데이터는 넣지 않습니다.
  function appendItem(item) {
    if (item.id == null || String(item.id) === '') throw new TypeError('물품 ID가 필요합니다.');
    const id = String(item.id);
    const fragment = page.querySelector('#map-item-template').content.cloneNode(true);
    const card = fragment.querySelector('li');
    const button = card.querySelector('[data-item-select]');
    card.dataset.itemId = button.dataset.itemId = id;
    card.dataset.itemType = item.type === 'lost' || item.type === '분실물' ? 'lost' : 'found';
    fillFields(card, item);
    const photo = card.querySelector('[data-field="photo"]');
    if (item.photo) {
      photo.addEventListener('error', () => { photo.hidden = true; }, { once: true });
      photo.alt = item.name ?? '';
      photo.src = item.photo;
      photo.hidden = false;
    }
    button.addEventListener('click', () => selectItem(id, button));
    const old = [...list.children].find(node => node.dataset.itemId === id);
    if (old) old.replaceWith(card); else list.append(card);
    items.set(id, { ...item });
    setResultsState();
    if (selectedId === id) selectItem(id, button);
    return card;
  }
  // SDK 담당자가 계산한 화면 좌표(컨테이너 너비/높이에 대한 0~100%)만 받습니다.
  // 실제 위경도 변환은 여기서 하지 않습니다. SDK 자체 마커를 쓰면 이 함수는 불필요합니다.
  function setMarkerPosition(id, position) {
    id = String(id);
    if (!items.has(id)) return false;
    if (![position.x, position.y].every(value => Number.isFinite(value) && value >= 0 && value <= 100)) return false;
    let marker = [...markers.children].find(node => node.dataset.itemId === id);
    if (!marker) {
      marker = page.querySelector('#map-marker-template').content.firstElementChild.cloneNode(true);
      marker.dataset.itemId = id;
      marker.addEventListener('click', () => selectItem(id, marker));
      markers.append(marker);
    }
    marker.setAttribute('aria-label', items.get(id).name ?? '물품');
    marker.setAttribute('aria-pressed', String(selectedId === id));
    marker.style.left = `${position.x}%`;
    marker.style.top = `${position.y}%`;
    return true;
  }
  function clearItems() {
    closeSelection();
    items.clear();
    list.replaceChildren();
    markers.replaceChildren();
    setResultsState();
  }
  const dateInputs = [...form.querySelectorAll('input[type="date"]')];
  function syncDates() {
    dateInputs.forEach(input => { input.toggleAttribute('data-empty', !input.value); });
    // 날짜 범위를 네이티브 입력 제약으로 제한합니다.
    form.elements.endDate.min = form.elements.startDate.value;
    form.elements.startDate.max = form.elements.endDate.value;
  }
  dateInputs.forEach(input => input.addEventListener('input', syncDates));
  // reset의 기본 동작이 입력값을 비운 다음 표시와 날짜 제약을 갱신합니다.
  form.addEventListener('reset', () => setTimeout(syncDates, 0));
  form.addEventListener('submit', event => {
    event.preventDefault();
    // TODO 검색 API: 이 이벤트의 filters를 서버 요청에 사용하고 응답으로 clearItems/appendItem 호출.
    emit('eum:map-search', { filters: Object.fromEntries(new FormData(form)) });
  });
  page.querySelectorAll('[data-map-action]').forEach(button => button.addEventListener('click', () => {
    // TODO SDK: zoom-in/out은 지도 확대/축소, search-area는 현재 지도 bounds 검색에 연결.
    // 이미지 확대나 가짜 검색 결과는 만들지 않습니다.
    emit('eum:map-action', { action: button.dataset.mapAction, filters: Object.fromEntries(new FormData(form)) });
  }));
  panel.querySelector('[data-detail-close]').addEventListener('click', () => closeSelection(true));
  page.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !panel.hidden) { event.preventDefault(); closeSelection(true); }
  });
  panel.querySelector('[data-item-detail]').addEventListener('click', () => {
    // TODO 물품 상세 페이지가 준비되면 이 ID로 상세 화면 이동을 연결합니다.
    emit('eum:map-detail', { id: selectedId });
  });
  // 지역/분류 option 데이터는 담당자가 [data-filter] select에 추가할 수 있습니다.
  // home.js의 Google Maps 생성 방식은 SDK 연결 시 참고하되 locate() 자동 호출은 재사용하지 않습니다.
  window.eumMapUI = { appendItem, clearItems, selectItem, closeSelection, setMarkerPosition, setResultsState };
  syncDates();
  setResultsState();
})();
