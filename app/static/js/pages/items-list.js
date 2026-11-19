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


// ── 서버 연결 ───────────────────────────────────────────────
// API 응답(app/routes/items.py) → appendLostItem이 쓰는 필드 이름으로 바꿉니다.
function toCardItem(apiItem) {
  return {
    id: apiItem.id,
    type: apiItem.type,
    name: apiItem.title,
    category: apiItem.category,
    foundDate: (apiItem.lostAt ?? apiItem.foundAt).slice(0, 10).replaceAll('-', '.'),
    storagePlace: apiItem.placeName,
    // 분실물은 상세 장소를 비워 둘 수 있으므로 지역으로 대신 보여 줍니다.
    lostPlace: apiItem.placeName || [apiItem.province, apiItem.district].filter(Boolean).join(' '),
    foundPlace: [apiItem.province, apiItem.district].filter(Boolean).join(' '),
    photo: apiItem.photoUrl,
  };
}

const itemForm = document.querySelector('#item-filters');
const provinceSelect = itemForm.querySelector('[data-filter="province"]');
const districtSelect = itemForm.querySelector('[data-filter="district"]');
const categorySelect = itemForm.querySelector('[data-filter="category"]');
let itemRegions = {};
let itemRequestSeq = 0;

function fillOptions(select, values) {
  // 첫 번째 option(선택해주세요 / 전체 물품)은 남기고 나머지를 다시 채웁니다.
  select.replaceChildren(select.options[0]);
  for (const value of values) select.append(new Option(value, value));
}

function updateDistrictOptions() {
  const districts = itemRegions[provinceSelect.value] || [];
  fillOptions(districtSelect, districts);
  districtSelect.disabled = !provinceSelect.value;
}

async function loadItemFilterOptions() {
  const res = await EumItems.filters();
  if (!res.ok) return; // 선택지가 없어도 목록 자체는 볼 수 있게 둡니다.
  itemRegions = res.regions;
  fillOptions(provinceSelect, Object.keys(itemRegions));
  fillOptions(categorySelect, res.categories);
  updateDistrictOptions();
}

function currentItemFilters() {
  const data = new FormData(itemForm);
  return {
    type: data.get('type'),
    province: data.get('province'),
    district: districtSelect.disabled ? '' : data.get('district'),
    category: data.get('category'),
    startDate: data.get('startDate'),
    endDate: data.get('endDate'),
  };
}

async function loadItems() {
  const seq = ++itemRequestSeq;
  document.querySelector('[data-item-list]').replaceChildren();
  setItemResultsState('loading');
  const res = await EumItems.list(currentItemFilters());
  if (seq !== itemRequestSeq) return; // 그사이 새 검색을 시작했으면 이전 응답은 버립니다.
  if (!res.ok) {
    document.querySelector('[data-item-error] p').textContent = res.message;
    setItemResultsState('error');
    return;
  }
  // 조건을 걸었는데 결과가 없으면 "등록된 물건이 없다"가 아니라 "조건에 맞는 물건이 없다"로 안내합니다.
  const filtered = Object.values(currentItemFilters()).some(Boolean);
  document.querySelector('[data-item-empty] h2').textContent =
    filtered ? '조건에 맞는 물건이 없어요' : '아직 등록된 분실물이 없어요';
  res.items.forEach((item) => appendLostItem(toCardItem(item)));
  setItemResultsState('success');
}

function checkItemDates() {
  const { startDate, endDate } = currentItemFilters();
  setItemDateError(Boolean(startDate && endDate && startDate > endDate));
}

provinceSelect.addEventListener('change', updateDistrictOptions);
for (const input of itemForm.querySelectorAll('input[type="date"]')) {
  input.addEventListener('change', checkItemDates);
}
itemForm.querySelector('[data-filter-apply]').addEventListener('click', loadItems);
document.querySelector('[data-item-retry]').addEventListener('click', loadItems);

// 초기화는 입력값과 날짜 오류 표시를 지우고 전체 목록을 다시 불러옵니다.
itemForm.addEventListener('reset', () => {
  setItemDateError(false);
  setTimeout(() => { updateDistrictOptions(); loadItems(); }); // reset이 값을 지운 뒤에 실행
});

loadItemFilterOptions();
loadItems();
