// 지도에서 찾기 화면.
// - Google 지도에 분실·습득물 핀을 찍고, 아래 목록 카드·상세 패널과 선택 상태를 맞춥니다.
// - 시·도를 고르지 않으면 "현재 지도 화면 범위"로, 고르면 "그 지역"으로 검색합니다. (GET /api/items)
// - 위치 권한은 자동으로 묻지 않습니다. "내 위치로 이동(◎)" 버튼을 눌렀을 때만 요청합니다.
(() => {
  const page = document.querySelector('.map-page');
  const list = page.querySelector('[data-item-list]');
  const results = page.querySelector('[data-item-results]');
  const resultsTitle = page.querySelector('[data-results-title]');
  const regionText = page.querySelector('[data-map-region]');
  const emptyText = page.querySelector('[data-item-empty]');
  const panel = page.querySelector('[data-map-detail]');
  const detailButton = panel.querySelector('[data-item-detail]');
  const canvas = page.querySelector('[data-map-canvas]');
  const notice = page.querySelector('[data-map-notice]');
  const researchButton = page.querySelector('[data-map-action="search-area"]');
  const publicToggle = page.querySelector('[data-public-toggle]');
  const publicStatus = page.querySelector('[data-public-map-status]');
  const form = page.querySelector('#map-filters');
  const provinceSelect = form.elements.province;
  const districtSelect = form.elements.district;
  const categorySelect = form.elements.category;

  const DEFAULT_CENTER = { lat: 37.5124, lng: 126.9393 }; // 서울 동작구
  const DEFAULT_ZOOM = 15;
  const RESULT_LIMIT = 200; // 서버 최대 건수 (app/routes/items.py)
  const PIN_COLORS = { found: '#142B35', lost: '#005BAC', public: '#6451aa', selected: '#087C72' };

  const items = new Map();    // id → 카드 데이터
  const markers = new Map();  // id → google.maps.Marker
  let regions = {};
  let selectedId = null;
  let selectionTrigger = null;
  let map = null;
  let mapFailed = false;
  let userMarker = null;
  let programmaticMove = false; // 코드가 지도를 옮기는 중이면 "다시 검색" 버튼을 띄우지 않습니다.
  let requestSeq = 0;
  const targetId = new URLSearchParams(location.search).get('item');
  let viewingTarget = Boolean(targetId);

  function emit(name, detail) {
    page.dispatchEvent(new CustomEvent(name, { bubbles: true, detail }));
  }
  const isLost = (item) => item.type === 'lost' || item.type === '분실물';
  const pinType = (item) => item.sourceUrl ? 'public' : (isLost(item) ? 'lost' : 'found');
  const hasPoint = (item) => Number.isFinite(item.lat) && Number.isFinite(item.lng);

  function pinIcon(type, selected) {
    const color = selected ? PIN_COLORS.selected : PIN_COLORS[type] || PIN_COLORS.found;
    const [w, h] = selected ? [48, 55] : [36, 42];
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="40" height="46" viewBox="0 0 40 46">` +
      `<path d="M20 3C10.6 3 4 10.1 4 19C4 29.2 20 43 20 43C20 43 36 29.2 36 19C36 10.1 29.4 3 20 3Z" fill="${color}" stroke="white" stroke-width="2.5"/>` +
      `<circle cx="20" cy="18.5" r="5" fill="white"/></svg>`;
    return {
      url: `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(svg)}`,
      scaledSize: new google.maps.Size(w, h),
      anchor: new google.maps.Point(w / 2, h),
    };
  }

  function showNotice(message) {
    notice.textContent = message;
    notice.hidden = !message;
  }

  let moveTimer = null;
  function moveMap(action) {
    programmaticMove = true;
    action();
    // 지도가 실제로 움직이지 않으면 idle이 오지 않을 수 있어 시간으로도 풀어 줍니다.
    clearTimeout(moveTimer);
    const release = () => { clearTimeout(moveTimer); programmaticMove = false; };
    google.maps.event.addListenerOnce(map, 'idle', release);
    moveTimer = setTimeout(release, 1500);
  }

  function createMap(center, zoom) {
    canvas.replaceChildren();
    const created = new google.maps.Map(canvas, {
      center, zoom,
      colorScheme: document.documentElement.getAttribute('data-theme') === 'dark' ? 'DARK' : 'LIGHT',
      disableDefaultUI: true,
      scaleControl: true,
      clickableIcons: false,
      gestureHandling: 'greedy',
    });
    // 사용자가 지도를 직접 옮기거나 확대·축소하면 "이 지역에서 다시 검색"을 보여 줍니다.
    created.addListener('dragend', () => { researchButton.hidden = false; });
    created.addListener('zoom_changed', () => { if (!programmaticMove) researchButton.hidden = false; });
    created.addListener('click', () => { if (selectedId) closeSelection(); });
    return created;
  }

  async function initMap() {
    try {
      await EumMaps.load();
    } catch {
      failMap('지도를 불러오지 못했어요. 목록으로 결과를 보여 드릴게요.');
      return;
    }
    if (mapFailed) return;
    map = createMap(DEFAULT_CENTER, DEFAULT_ZOOM);
    google.maps.event.addListenerOnce(map, 'idle', () => {
      if (viewingTarget) {
        renderMarkers();
        if (selectedId) selectItem(selectedId);
      } else if (!requestSeq) search();
    });
  }

  window.addEventListener('eum:maps-unavailable', () => failMap('Google 지도 키를 확인하지 못했어요. 목록으로 결과를 보여 드릴게요.'));

  function failMap(message) {
    if (mapFailed) return;
    mapFailed = true;
    map = null;
    markers.clear();
    researchButton.hidden = true;
    page.querySelector('.map-zoom').hidden = true;
    showNotice(message);
    if (!viewingTarget) search();
    else if (selectedId) panel.querySelector('[data-detail-note]').textContent = message;
  }

  // 다크 모드 전환: colorScheme은 바꿀 수 없어서 같은 위치로 지도를 새로 만들고 핀을 옮겨 붙입니다.
  window.addEventListener('eum:themechange', () => {
    if (!map) return;
    const previous = map;
    map = createMap(previous.getCenter(), previous.getZoom());
    markers.forEach((marker) => marker.setMap(map));
    if (userMarker) userMarker.setMap(map);
    google.maps.event.clearInstanceListeners(previous);
  });

  // ── 핀 ────────────────────────────────────────────────────
  function renderMarkers() {
    markers.forEach((marker) => marker.setMap(null));
    markers.clear();
    if (!map) return;
    items.forEach((item, id) => {
      if (!hasPoint(item)) return;
      const marker = new google.maps.Marker({
        map,
        position: { lat: item.lat, lng: item.lng },
        title: `${item.sourceName || (isLost(item) ? '분실물' : '습득물')} · ${item.name}`,
        icon: pinIcon(pinType(item), id === selectedId),
        zIndex: id === selectedId ? 1000 : 1,
      });
      marker.addListener('click', () => selectItem(id));
      markers.set(id, marker);
    });
  }

  function updateMarkerIcons() {
    markers.forEach((marker, id) => {
      const item = items.get(id);
      marker.setIcon(pinIcon(pinType(item), id === selectedId));
      marker.setZIndex(id === selectedId ? 1000 : 1);
    });
  }

  // ── 목록 카드·상세 패널 ─────────────────────────────────────
  function fillFields(root, item) {
    root.querySelectorAll('[data-field]:not(img)').forEach((node) => {
      node.textContent = item[node.dataset.field] ?? '';
      if (node.dataset.field === 'name') node.title = item.name ?? '';
    });
    root.querySelectorAll('[data-date-label]').forEach((node) => { node.textContent = item.dateLabel || (isLost(item) ? '분실일' : '습득일'); });
  }

  function setResultsState() {
    const count = list.childElementCount;
    results.dataset.state = count ? 'list' : 'empty';
    results.querySelector('[data-item-count]').textContent = count;
    emptyText.hidden = count > 0;
  }

  function closeSelection(restoreFocus = false) {
    selectedId = null;
    panel.hidden = true;
    delete panel.dataset.itemId;
    page.querySelectorAll('[data-item-select]').forEach((node) => node.setAttribute('aria-pressed', 'false'));
    updateMarkerIcons();
    if (restoreFocus && selectionTrigger?.isConnected) selectionTrigger.focus({ preventScroll: true });
    emit('eum:map-selection', { id: null });
  }

  // 핀·카드 어느 쪽을 눌러도 같은 함수로 선택합니다.
  function selectItem(id, trigger) {
    id = String(id);
    const item = items.get(id);
    if (!item) return false;
    selectedId = id;
    const card = [...list.children].find((node) => node.dataset.itemId === id);
    selectionTrigger = trigger ?? card?.querySelector('button');

    const lost = isLost(item);
    fillFields(panel, { ...item, storagePlace: item.sourceUrl ? item.storagePlace : `${lost ? '분실 장소' : '보관 장소'} · ${item.storagePlace || '정보 없음'}` });
    panel.querySelector('[data-detail-note]').textContent = item.sourceUrl ? (hasPoint(item) ? item.locationLabel : '지도 위치 미확인')
      : (lost ? '이 물건을 보셨다면 습득물로 등록해 주인에게 알려 주세요.' : '방문 전 보관 장소에 물건이 있는지 먼저 확인하세요.');
    detailButton.dataset.itemId = id;
    detailButton.href = item.sourceUrl || EumItems.detailUrl(id);
    detailButton.textContent = item.sourceUrl ? '공식 데이터 출처 →' : '상세 정보 보기 →';
    panel.dataset.itemId = id;
    panel.hidden = false;

    page.querySelectorAll('[data-item-select]').forEach((node) => {
      node.setAttribute('aria-pressed', String(node.dataset.itemId === id));
    });
    updateMarkerIcons();
    if (map && hasPoint(item)) centerOnItem(item);
    else if (map && item.locationQuery) locatePublicItem(item);
    else if (mapFailed) panel.querySelector('[data-detail-note]').textContent = notice.textContent;

    // 선택한 카드가 목록의 가로 스크롤 안에서 보이게 합니다. (페이지 위치는 그대로)
    if (card) {
      const box = card.getBoundingClientRect(), viewport = list.getBoundingClientRect();
      if (box.left < viewport.left) list.scrollLeft -= viewport.left - box.left;
      else if (box.right > viewport.right) list.scrollLeft += box.right - viewport.right;
    }
    emit('eum:map-selection', { id });
    return true;
  }

  function centerOnItem(item) {
    moveMap(() => {
      if (viewingTarget) map.setZoom(16);
      map.setCenter({ lat: item.lat, lng: item.lng });
      if (window.matchMedia('(max-width: 700px)').matches) map.panBy(0, 110);
    });
    if (viewingTarget) researchButton.hidden = false;
  }

  async function locatePublicItem(item) {
    const note = panel.querySelector('[data-detail-note]');
    note.textContent = '등록된 장소의 위치를 확인하고 있어요.';
    item.lookup ??= new google.maps.Geocoder().geocode({
      address: item.locationQuery, componentRestrictions: { country: 'KR' }, region: 'KR',
    }).catch(() => null);
    const response = await item.lookup;
    if (!map || items.get(String(item.id)) !== item || selectedId !== String(item.id)) return;
    const candidates = response?.results.filter(result => !result.partial_match &&
      result.types.some(type => ['street_address', 'premise', 'subpremise', 'establishment', 'point_of_interest',
        'transit_station', 'bus_station', 'train_station', 'subway_station'].includes(type))) || [];
    if (candidates.length !== 1) {
      note.textContent = '정확한 위치를 확인할 수 없어요. 등록된 보관 장소를 참고해 주세요.';
      return;
    }
    Object.assign(item, candidates[0].geometry.location.toJSON());
    note.textContent = item.locationLabel;
    selectionTrigger?.querySelector('[data-no-pin]')?.setAttribute('hidden', '');
    renderMarkers();
    centerOnItem(item);
  }

  async function openTarget() {
    const seq = ++requestSeq;
    const fromPublic = targetId.startsWith('seoul:');
    publicToggle.checked = fromPublic;
    page.querySelector('[data-public-legend]').hidden = !fromPublic;
    page.querySelector('[data-public-list-link]').hidden = !fromPublic;
    resultsTitle.textContent = '선택한 물품';
    regionText.textContent = '물품을 불러오는 중…';
    const response = fromPublic ? await EumItems.publicFeed({ item: targetId }) :
      (/^[1-9]\d*$/.test(targetId) && await EumItems.detail(targetId));
    if (seq !== requestSeq) return;
    regionText.textContent = '';
    if (!response?.ok) {
      emptyText.textContent = response?.message || '선택한 물품을 찾을 수 없어요.';
      if (!mapFailed) showNotice(emptyText.textContent);
      return;
    }
    appendItem(toCardItem(response.item));
    renderMarkers();
    selectItem(targetId);
  }

  // item: {id, type, name, category, status, storagePlace, foundDate, region, lat, lng, photo?}
  function appendItem(item) {
    if (item.id == null || String(item.id) === '') throw new TypeError('물품 ID가 필요합니다.');
    const id = String(item.id);
    const fragment = page.querySelector('#map-item-template').content.cloneNode(true);
    const card = fragment.querySelector('li');
    const button = card.querySelector('[data-item-select]');
    card.dataset.itemId = button.dataset.itemId = id;
    card.dataset.itemType = isLost(item) ? 'lost' : 'found';
    fillFields(card, item);
    card.querySelector('[data-no-pin]').hidden = hasPoint(item) || mapFailed;
    const photo = card.querySelector('[data-field="photo"]');
    if (item.photo) {
      photo.addEventListener('error', () => { photo.hidden = true; }, { once: true });
      photo.alt = item.name ?? '';
      photo.src = item.photo;
      photo.hidden = false;
    }
    button.addEventListener('click', () => selectItem(id, button));
    const old = [...list.children].find((node) => node.dataset.itemId === id);
    if (old) old.replaceWith(card); else list.append(card);
    items.set(id, { ...item });
    setResultsState();
    return card;
  }

  function clearItems() {
    closeSelection();
    items.clear();
    list.replaceChildren();
    renderMarkers();
    setResultsState();
  }

  // API 응답(app/routes/items.py) → 카드 데이터
  function toCardItem(apiItem) {
    if (apiItem.source) {
      return {
        id: apiItem.id, type: 'found', name: apiItem.title, status: apiItem.sourceName,
        category: apiItem.category, sourceName: apiItem.sourceName, sourceUrl: apiItem.sourceUrl,
        region: apiItem.status, foundDate: apiItem.date, dateLabel: apiItem.dateLabel,
        storagePlace: [apiItem.placeName, apiItem.organization].filter(Boolean).join(' · '),
        lat: apiItem.lat, lng: apiItem.lng, locationLabel: apiItem.locationLabel,
        locationQuery: apiItem.locationQuery,
      };
    }
    const lost = apiItem.type === 'lost';
    const storageStatus = !lost && apiItem.status && apiItem.status !== '보관중' ? ` · ${apiItem.status}` : '';
    return {
      id: apiItem.id,
      type: lost ? 'lost' : 'found',
      name: apiItem.title,
      category: apiItem.category,
      status: (lost ? '분실물' : '습득물') + storageStatus,
      storagePlace: apiItem.placeName,
      foundDate: (apiItem.foundAt || '').slice(0, 10).replaceAll('-', '.'),
      region: [apiItem.province, apiItem.district].filter(Boolean).join(' '),
      lat: apiItem.lat,
      lng: apiItem.lng,
      photo: apiItem.photoUrl,
    };
  }

  // ── 검색 ──────────────────────────────────────────────────
  function currentFilters() {
    const data = new FormData(form);
    return {
      type: data.get('type') || '',
      province: data.get('province') || '',
      district: districtSelect.disabled ? '' : (data.get('district') || ''),
      category: data.get('category') || '',
      startDate: data.get('startDate') || '',
      endDate: data.get('endDate') || '',
    };
  }

  function resultsHeading(type) {
    return type === 'found' ? '습득물' : type === 'lost' ? '분실물' : '분실·습득물';
  }

  async function search() {
    const filters = currentFilters();
    if (filters.startDate && filters.endDate && filters.startDate > filters.endDate) {
      showNotice('종료일은 시작일과 같거나 이후로 골라 주세요.');
      return;
    }
    const byRegion = Boolean(filters.province) || !map;
    const params = { ...filters };
    if (!byRegion) {
      const bounds = map.getBounds();
      if (bounds) {
        const ne = bounds.getNorthEast(), sw = bounds.getSouthWest();
        Object.assign(params, { minLat: sw.lat(), maxLat: ne.lat(), minLng: sw.lng(), maxLng: ne.lng() });
      }
    }

    const seq = ++requestSeq;
    if (viewingTarget) {
      viewingTarget = false;
      const url = new URL(location.href);
      url.searchParams.delete('item');
      history.replaceState(null, '', url);
    }
    researchButton.hidden = true;
    if (!mapFailed) showNotice('');
    results.setAttribute('aria-busy', 'true');
    regionText.textContent = '불러오는 중…';
    const showPublic = publicToggle.checked;
    page.querySelector('[data-public-legend]').hidden = !showPublic;
    page.querySelector('[data-public-list-link]').hidden = !showPublic;
    publicStatus.hidden = !showPublic;
    const eligible = showPublic && filters.type !== 'lost' && (!filters.province || filters.province === '서울특별시');
    const publicRequest = eligible && EumItems.publicFeed({ view: map ? 'map' : '',
      startDate: filters.startDate, endDate: filters.endDate,
      minLat: params.minLat, maxLat: params.maxLat, minLng: params.minLng, maxLng: params.maxLng });
    if (showPublic) publicStatus.textContent = eligible ? '서울시 공공데이터를 불러오고 있어요.' : '서울시 공공데이터는 서울 습득물 검색에 표시돼요.';
    const res = await EumItems.list(params);
    if (seq !== requestSeq) return; // 그 사이에 새 검색을 시작했으면 이전 응답은 버립니다.
    results.removeAttribute('aria-busy');

    clearItems();
    resultsTitle.textContent = `${byRegion && filters.province ? '이 지역' : '지도 화면'}의 ${resultsHeading(filters.type)}`;
    const community = res.ok ? res.items : [];
    community.forEach((item) => appendItem(toCardItem(item)));
    renderMarkers();
    setResultsState();

    const where = filters.province
      ? `${filters.province} ${filters.district || '전체'}`
      : (map ? '현재 지도 화면 기준' : '전체 지역');
    const capped = community.length >= RESULT_LIMIT ? ` · 최근 ${RESULT_LIMIT}건까지 보여요` : '';
    regionText.textContent = res.ok ? where + capped : res.message;
    const filtered = Boolean(filters.type || filters.category || filters.startDate || filters.endDate);
    emptyText.textContent = filtered
      ? '조건에 맞는 물건이 없어요. 조건을 바꾸거나 지도를 옮겨 보세요.'
      : '이 지역에 등록된 물건이 없어요. 지도를 옮기거나 축소해 보세요.';

    if (publicRequest) {
      const feed = await publicRequest;
      if (seq !== requestSeq) return;
      publicStatus.textContent = feed.message ?? `서울시 공공데이터 ${feed.items.length}건`;
      if (feed.ok) {
        feed.items.forEach((item) => appendItem(toCardItem(item)));
        if (map) publicStatus.textContent += ` · 지도에 표시 ${feed.items.filter(hasPoint).length}건`;
        renderMarkers();
      }
    }
    if (map && filters.province && res.ok) fitToResults(filters);
    emit('eum:map-search', { filters, count: items.size });
  }

  // 지역으로 검색했으면 결과 핀이 모두 보이게 지도를 맞춥니다. 핀이 없으면 지역 이름으로 위치를 찾습니다.
  async function fitToResults(filters) {
    const points = [...items.values()].filter(hasPoint);
    if (points.length === 1) {
      moveMap(() => { map.setCenter({ lat: points[0].lat, lng: points[0].lng }); map.setZoom(16); });
      return;
    }
    if (points.length > 1) {
      const bounds = new google.maps.LatLngBounds();
      points.forEach((p) => bounds.extend({ lat: p.lat, lng: p.lng }));
      moveMap(() => map.fitBounds(bounds, 64));
      return;
    }
    try {
      const { results: found } = await new google.maps.Geocoder().geocode({
        address: `${filters.province} ${filters.district}`.trim(), region: 'KR',
      });
      const viewport = found[0]?.geometry.viewport;
      if (viewport) moveMap(() => map.fitBounds(viewport));
    } catch { /* Geocoding API가 꺼져 있으면 지도는 그대로 둡니다. */ }
  }

  // ── 내 위치 ───────────────────────────────────────────────
  function locate() {
    if (!map) return;
    if (!navigator.geolocation) { showNotice('이 브라우저에서는 위치 정보를 쓸 수 없어요.'); return; }
    showNotice('내 위치를 확인하는 중…');
    navigator.geolocation.getCurrentPosition((pos) => {
      showNotice('');
      const here = { lat: pos.coords.latitude, lng: pos.coords.longitude };
      if (!userMarker) {
        userMarker = new google.maps.Marker({
          map, title: '내 위치', zIndex: 2000,
          icon: { path: google.maps.SymbolPath.CIRCLE, scale: 8, fillColor: '#4285F4', fillOpacity: 1, strokeColor: '#ffffff', strokeWeight: 3 },
        });
      }
      userMarker.setPosition(here);
      // 내 위치로 옮기면 지역 조건 대신 지도 화면 기준으로 다시 찾습니다.
      provinceSelect.value = '';
      updateDistrictOptions();
      moveMap(() => { map.setCenter(here); map.setZoom(DEFAULT_ZOOM); });
      google.maps.event.addListenerOnce(map, 'idle', () => search());
    }, () => {
      showNotice('위치 정보를 가져오지 못했어요. 브라우저의 위치 권한을 확인해 주세요.');
    }, { enableHighAccuracy: false, timeout: 15000, maximumAge: 5 * 60 * 1000 });
  }

  // ── 필터 ──────────────────────────────────────────────────
  function fillOptions(select, values) {
    select.replaceChildren(select.options[0]);
    for (const value of values) select.append(new Option(value, value));
  }
  function updateDistrictOptions() {
    fillOptions(districtSelect, regions[provinceSelect.value] || []);
    districtSelect.disabled = !provinceSelect.value;
  }
  async function loadFilterOptions() {
    const res = await EumItems.filters();
    if (!res.ok) return; // 선택지가 없어도 지도 화면 기준 검색은 할 수 있습니다.
    regions = res.regions;
    fillOptions(provinceSelect, Object.keys(regions));
    fillOptions(categorySelect, res.categories);
    updateDistrictOptions();
  }

  const dateInputs = [...form.querySelectorAll('input[type="date"]')];
  function syncDates() {
    dateInputs.forEach((input) => { input.toggleAttribute('data-empty', !input.value); });
    form.elements.endDate.min = form.elements.startDate.value;
    form.elements.startDate.max = form.elements.endDate.value;
  }
  dateInputs.forEach((input) => input.addEventListener('input', syncDates));
  provinceSelect.addEventListener('change', updateDistrictOptions);
  publicToggle.addEventListener('change', search);
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    search();
  });
  // 초기화: 입력값을 비운 뒤(reset 기본 동작 이후) 지도 화면 기준으로 다시 찾습니다.
  form.addEventListener('reset', () => setTimeout(() => {
    syncDates();
    updateDistrictOptions();
    search();
  }, 0));

  // ── 지도 위 버튼 ───────────────────────────────────────────
  page.querySelectorAll('[data-map-action]').forEach((button) => button.addEventListener('click', () => {
    const action = button.dataset.mapAction;
    if (action === 'search-area') {
      // 지도를 옮긴 뒤 다시 검색하면 지역 조건은 풀고 화면 범위로 찾습니다. (다른 조건은 유지)
      provinceSelect.value = '';
      updateDistrictOptions();
      search();
    } else if (action === 'locate') {
      locate();
    } else if (map) {
      map.setZoom(map.getZoom() + (action === 'zoom-in' ? 1 : -1));
    }
    emit('eum:map-action', { action });
  }));

  panel.querySelector('[data-detail-close]').addEventListener('click', () => closeSelection(true));
  detailButton.addEventListener('click', () => {
    emit('eum:map-detail', { id: selectedId });
  });
  page.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !panel.hidden) { event.preventDefault(); closeSelection(true); }
  });

  window.eumMapUI = { appendItem, clearItems, selectItem, closeSelection, setResultsState, search };
  syncDates();
  setResultsState();
  loadFilterOptions();
  if (viewingTarget) openTarget();
  initMap();
})();
