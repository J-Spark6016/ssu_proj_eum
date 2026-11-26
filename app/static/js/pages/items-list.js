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
  card.querySelector('[data-field="status"]').hidden = !item.status || ['보관중', '분실신고'].includes(item.status);
  card.firstElementChild.dataset.itemType = lost ? 'lost' : 'found';
  card.querySelector('[data-field="type"]').textContent = lost ? '분실물' : '습득물';
  card.querySelector('[data-date-label]').textContent = lost ? '분실일' : '습득일';
  card.querySelector('[data-place-label]').textContent = lost ? '분실 장소' : '보관 장소';
  if (lost) {
    card.querySelector('[data-field="foundDate"]').textContent = item.lostDate ?? item.foundDate ?? '';
    card.querySelector('[data-field="storagePlace"]').textContent = item.lostPlace ?? item.storagePlace ?? '';
    const foundPlace = card.querySelector('.item-found-place');
    if (foundPlace) foundPlace.hidden = true;
  }
  card.querySelector('[data-item-detail]').href = EumItems.detailUrl(item.id);
  if (Number.isFinite(item.lat) && Number.isFinite(item.lng)) {
    const link = card.querySelector('[data-map-link]');
    link.href = EumItems.mapUrl(item.id);
    link.hidden = false;
  }
  const photo = card.querySelector('[data-field="photo"]');
  if (item.photo) {
    photo.addEventListener('error', () => { photo.hidden = true; }, { once: true });
    photo.alt = item.name ?? '';
    photo.hidden = false;
    photo.src = item.photo;
  }
  list.append(card);
}

// list.html 관리
// 요청 시작/실패는 loading/error, 성공은 현재 ul의 항목 수로 결정
function setItemResultsState(state) {
  const results = document.querySelector('[data-item-results]');
  const count = results.querySelector('[data-item-list]').childElementCount;
  results.dataset.state = state === 'success' ? (count ? 'list' : 'empty') : state;
  results.querySelector('[data-item-count]').textContent = count;
  results.querySelector('[data-item-empty]').hidden = results.dataset.state !== 'empty';
  results.querySelector('[data-item-error]').hidden = state !== 'error';
  const loading = results.querySelector('[data-item-loading]');
  if (loading) loading.hidden = state !== 'loading';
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
  if (keywordForm) keywordForm.querySelector('button').disabled = loading || dateError;
}


// ── 서버 연결 ───────────────────────────────────────────────
const itemForm = document.querySelector('#item-filters');
const keywordForm = document.querySelector('[data-keyword-form]');
const sortSelect = document.querySelector('[data-community-items] [data-item-sort]');
const provinceSelect = itemForm.elements.province;
const districtSelect = itemForm.elements.district;
const categorySelect = itemForm.elements.category;
const mineLink = document.querySelector('[data-mine-link]');
const browsingPublic = Boolean(document.querySelector('[data-public-items]') && new URLSearchParams(location.search).get('view') === 'public');
const mine = Boolean(mineLink && new URLSearchParams(location.search).get('mine') === '1');
const loginLink = document.querySelector('[data-list-login]');
if (mine) {
  document.querySelector('[data-list-title]').textContent = '내 등록 목록';
  mineLink.textContent = '전체 분실·습득 목록 보기';
  mineLink.href = 'list.html';
  mineLink.hidden = false;
} else if (mineLink && !browsingPublic) {
  EumAuth.me().then((response) => { mineLink.hidden = !response.ok; });
}
let itemRegions = {};
let itemRequestSeq = 0;
let keyword = (new URLSearchParams(location.search).get('keyword') || '').trim().slice(0, 100);
if (keywordForm) keywordForm.elements.keyword.value = keyword;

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
    keyword,
    mine: mine ? '1' : '',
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
  const searchTerm = document.querySelector('[data-result-term]');
  if (searchTerm) searchTerm.textContent = keyword ? `‘${keyword}’ 검색 결과` : '전체 분실·습득물';
  document.querySelector('[data-item-list]').replaceChildren();
  setItemResultsState('loading');
  if (loginLink) loginLink.hidden = true;
  document.querySelector('[data-public-lookup]').href = EumItems.publicListUrl(keyword);
  const res = await EumItems.list({ ...currentItemFilters(), sort: sortSelect.value });
  if (seq !== itemRequestSeq) return; // 그사이 새 검색을 시작했으면 이전 응답은 버립니다.
  if (!res.ok) {
    document.querySelector('[data-item-error] p').textContent = res.message;
    if (mine && res.code === 'NOT_LOGGED_IN') {
      loginLink.href = `../auth/login.html?next=${encodeURIComponent(location.pathname + location.search)}`;
      loginLink.hidden = false;
    }
    setItemResultsState('error');
    return;
  }
  // 조건을 걸었는데 결과가 없으면 "등록된 물건이 없다"가 아니라 "조건에 맞는 물건이 없다"로 안내합니다.
  const { mine: _mine, ...filters } = currentItemFilters();
  const filtered = Object.values(filters).some(Boolean);
  document.querySelector('[data-item-empty] h2').textContent =
    filtered ? '조건에 맞는 물건이 없어요' : mine ? '내가 등록한 물품이 없어요' : '아직 등록된 분실물이 없어요';
  res.items.forEach((item) => appendLostItem(EumItems.card(item)));
  setItemResultsState('success');
}

function checkItemDates() {
  const { startDate, endDate } = currentItemFilters();
  setItemDateError(Boolean(startDate && endDate && startDate > endDate));
}

provinceSelect.addEventListener('change', updateDistrictOptions);
sortSelect.addEventListener('change', loadItems);
for (const input of itemForm.querySelectorAll('input[type="date"]')) {
  input.addEventListener('change', checkItemDates);
}
itemForm.addEventListener('submit', (event) => { event.preventDefault(); loadItems(); });
keywordForm?.addEventListener('submit', (event) => {
  event.preventDefault();
  keyword = keywordForm.elements.keyword.value.trim();
  const url = new URL(location.href);
  if (keyword) url.searchParams.set('keyword', keyword);
  else url.searchParams.delete('keyword');
  history.replaceState(null, '', url);
  loadItems();
});
document.querySelector('[data-item-retry]').addEventListener('click', loadItems);

// 초기화는 입력값과 날짜 오류 표시를 지우고 전체 목록을 다시 불러옵니다.
itemForm.addEventListener('reset', () => {
  setItemDateError(false);
  setTimeout(() => { updateDistrictOptions(); loadItems(); }); // reset이 값을 지운 뒤에 실행
});

if (!browsingPublic) {
  loadItemFilterOptions();
  loadItems();
}
