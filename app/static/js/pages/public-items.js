(() => {
  const panel = document.querySelector('[data-public-items]');
  const params = new URLSearchParams(location.search);
  if (!panel || params.get('view') !== 'public') return;

  document.querySelector('[data-community-items]').hidden = true;
  document.querySelector('[data-community-tab]').removeAttribute('aria-current');
  document.querySelector('[data-public-tab]').setAttribute('aria-current', 'page');
  panel.hidden = false;
  const form = panel.querySelector('form');
  const { keyword } = form.elements;
  const list = panel.querySelector('[data-public-list]');
  const status = panel.querySelector('[data-public-status]');
  const pager = panel.querySelector('[data-public-pages]');
  const prev = pager.querySelector('[data-public-previous]');
  const next = pager.querySelector('[data-public-next]');
  let requestNumber = 0;
  let currentPage = Math.max(1, Math.min(1000, Number.parseInt(params.get('page'), 10) || 1));
  keyword.value = (params.get('keyword') || '').slice(0, 100);
  let currentKeyword = keyword.value.trim();

  function card(item) {
    const node = panel.querySelector('#public-item-template').content.firstElementChild.cloneNode(true);
    const fields = {
      'source-name': [item.sourceName, item.category].filter(Boolean).join(' · '), title: item.title,
      'date-label': item.dateLabel, date: item.date, 'place-label': item.placeLabel,
      place: item.placeName, status: item.status, organization: item.organization,
    };
    for (const [field, value] of Object.entries(fields)) node.querySelector(`[data-${field}]`).textContent = value || '미기재';
    node.querySelector('[data-organization-row]').hidden = !item.organization;
    const locationSearch = node.querySelector('[data-location-search]');
    if (item.locationSearchUrl) {
      locationSearch.href = item.locationSearchUrl;
      locationSearch.hidden = false;
    }
    return node;
  }

  async function load(page) {
    const request = ++requestNumber;
    currentPage = page;
    const url = new URL(location.href);
    url.searchParams.delete('source');
    url.searchParams.set('page', page);
    if (currentKeyword) url.searchParams.set('keyword', currentKeyword);
    else url.searchParams.delete('keyword');
    history.replaceState(null, '', url);
    list.replaceChildren();
    status.textContent = '공공 자료를 불러오고 있어요.';
    pager.hidden = true;
    const response = await EumItems.publicFeed({ page, keyword: currentKeyword });
    if (request !== requestNumber) return;
    if (!response.ok) { status.textContent = response.message; return; }
    list.append(...response.items.map(card));
    status.textContent = response.items.length ? '' : '이 페이지에서 조건에 맞는 물품을 찾지 못했어요.';
    pager.querySelector('[data-public-page]').textContent = `${page}페이지`;
    prev.disabled = page === 1;
    next.disabled = !response.hasMore || page === 1000;
    pager.hidden = page === 1 && !response.hasMore;
  }

  form.addEventListener('submit', (event) => { event.preventDefault(); currentKeyword = keyword.value.trim(); load(1); });
  prev.addEventListener('click', () => load(currentPage - 1));
  next.addEventListener('click', () => load(currentPage + 1));
  load(currentPage);
})();
