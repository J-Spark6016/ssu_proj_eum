// 검색 화면 (items/search.html)
// 검색어(?keyword=)와 상세 필터로 DB의 분실·습득물을 찾아 카드로 보여 줍니다. API: EumItems.list / EumItems.filters
(() => {
  const keywordInput = document.querySelector('.search-box input[name="keyword"]');
  const searchButton = document.querySelector('.search-box .search-action');
  const sortSelect = document.querySelector('[data-item-sort]');
  const form = document.querySelector('#item-filters');
  const provinceSelect = form.querySelector('select[name="province"]');
  const districtSelect = form.querySelector('select[name="district"]');
  const categorySelect = form.querySelector('select[name="category"]');
  const applyButton = form.querySelector('.filter-secondary > .button');
  const dateInputs = form.querySelectorAll('input[type="date"]');
  const list = document.querySelector('[data-search-list]');
  const emptyCard = document.querySelector('[data-search-empty]');
  const status = document.querySelector('[data-search-status]');
  const title = document.querySelector('[data-search-title]');
  const count = document.querySelector('[data-search-count]');
  const template = document.querySelector('#search-card-template');

  let currentKeyword = (new URLSearchParams(location.search).get('keyword') || '').trim().slice(0, 100);
  let regions = {};
  let requestSeq = 0;
  let loading = false;

  // ── 필터 선택지 ────────────────────────────────────────
  function fillOptions(select, values) {
    select.replaceChildren(select.options[0]); // 첫 option(선택해주세요 / 전체 물품)은 남김
    for (const value of values) select.append(new Option(value, value));
  }

  function updateDistrictOptions() {
    fillOptions(districtSelect, regions[provinceSelect.value] || []);
    districtSelect.disabled = !provinceSelect.value;
  }

  async function loadFilterOptions() {
    const res = await EumItems.filters();
    if (!res.ok) return; // 선택지가 없어도 검색어 검색은 됩니다.
    regions = res.regions;
    fillOptions(provinceSelect, Object.keys(regions));
    fillOptions(categorySelect, res.categories);
    updateDistrictOptions();
  }

  // ── 버튼 상태 ──────────────────────────────────────────
  function dateRangeInvalid() {
    const [start, end] = [...dateInputs].map((input) => input.value);
    return Boolean(start && end && start > end);
  }

  function updateButtons() {
    const invalid = dateRangeInvalid();
    dateInputs.forEach((input) => input.setAttribute('aria-invalid', String(invalid)));
    applyButton.disabled = loading || invalid;
    // 다시 검색: 검색창 내용이 지금 결과의 검색어와 다를 때만
    searchButton.disabled = loading || keywordInput.value.trim() === currentKeyword;
  }

  // ── 결과 그리기 ────────────────────────────────────────
  function renderCard(item) {
    const card = template.content.cloneNode(true);
    const field = (name) => card.querySelector(`[data-field="${name}"]`);
    const lost = item.type === 'lost';
    field('category').textContent = `${lost ? '분실물' : '습득물'} · ${item.category}`;
    field('title').textContent = item.title;
    field('region').textContent = [item.province, item.district].filter(Boolean).join(' ') || '지역 정보 없음';
    // 서버는 분실물도 발생일을 foundAt으로 보냅니다.
    const day = item.foundAt.slice(0, 10);
    field('dateLabel').textContent = lost ? '분실일' : '습득일';
    field('foundAt').dateTime = day;
    field('foundAt').textContent = day.replaceAll('-', '.');
    field('placeLabel').textContent = lost ? '분실 장소' : '보관처';
    field('placeName').textContent = item.placeName;
    card.querySelector('.search-card').dataset.itemId = item.id;
    card.querySelector('[data-item-detail]').href = EumItems.detailUrl(item.id);
    if (item.photoUrl) {
      const fallback = card.querySelector('.search-photo-fallback');
      const photo = document.createElement('img');
      photo.className = 'search-photo';
      photo.alt = item.title;
      photo.loading = 'lazy';
      photo.src = item.photoUrl;
      // 사진을 못 불러오면 원래의 '사진 미등록' 표시로 되돌립니다.
      photo.addEventListener('error', () => photo.replaceWith(fallback), { once: true });
      fallback.replaceWith(photo);
    }
    return card;
  }

  function showHeading() {
    document.querySelector('[data-public-lookup]').href = EumItems.publicListUrl(currentKeyword);
    title.textContent = currentKeyword ? `‘${currentKeyword}’ 검색 결과` : '전체 분실·습득물';
  }

  async function search() {
    const seq = ++requestSeq;
    loading = true;
    updateButtons();
    showHeading();
    count.textContent = '';
    list.replaceChildren();
    emptyCard.hidden = true;
    status.hidden = false;
    status.textContent = '물건을 찾고 있어요. 잠시만 기다려 주세요.';

    const data = new FormData(form);
    const res = await EumItems.list({
      keyword: currentKeyword,
      sort: sortSelect.value,
      type: data.get('type'),
      province: data.get('province'),
      district: districtSelect.disabled ? '' : data.get('district'),
      category: data.get('category'),
      startDate: data.get('startDate'),
      endDate: data.get('endDate'),
    });
    if (seq !== requestSeq) return; // 그사이 새 검색을 시작했으면 이전 응답은 버림

    loading = false;
    updateButtons();
    if (!res.ok) {
      status.textContent = res.message;
      return;
    }
    count.textContent = `${res.items.length}건`;
    res.items.forEach((item) => list.append(renderCard(item)));
    status.hidden = res.items.length > 0;
    status.textContent = res.items.length ? '' : '선택한 검색어와 조건에 맞는 물건이 없습니다.';
    emptyCard.hidden = res.items.length > 0;
  }

  // ── 이벤트 ────────────────────────────────────────────
  function searchKeyword() {
    currentKeyword = keywordInput.value.trim();
    const url = new URL(location.href);
    if (currentKeyword) url.searchParams.set('keyword', currentKeyword);
    else url.searchParams.delete('keyword');
    history.replaceState(null, '', url); // 새로고침해도 같은 검색어가 유지되도록
    search();
  }

  keywordInput.addEventListener('input', updateButtons);
  keywordInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.isComposing) { // 한글 조합 중 Enter는 무시
      event.preventDefault();
      searchKeyword();
    }
  });
  searchButton.addEventListener('click', searchKeyword);
  sortSelect.addEventListener('change', search);
  applyButton.addEventListener('click', search);
  provinceSelect.addEventListener('change', updateDistrictOptions);
  dateInputs.forEach((input) => input.addEventListener('change', updateButtons));
  form.addEventListener('reset', () => {
    setTimeout(() => { updateDistrictOptions(); updateButtons(); search(); }); // reset이 값을 지운 뒤 실행
  });

  keywordInput.value = currentKeyword;
  loadFilterOptions();
  search();
})();
