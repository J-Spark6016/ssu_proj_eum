(() => {
  const open = document.querySelector('[data-location-open]');
  const form = open.form;
  const place = form.querySelector('[data-item-place]');
  const dialog = document.createElement('dialog');
  dialog.className = 'item-location-dialog';
  dialog.setAttribute('aria-labelledby', 'item-location-title');
  dialog.innerHTML = `
    <h2 id="item-location-title">물품 위치 선택</h2>
    <p>주소를 검색하거나 지도에서 물건이 있던 위치를 선택해 주세요.</p>
    <div data-location-map aria-label="물품 위치 지도"></div>
    <p data-location-status role="status"></p>
    <div class="item-location-actions">
      <button class="button register-secondary" type="button" data-location-search disabled>입력한 주소 찾기</button>
      <button class="button register-secondary" type="button" data-location-close>취소</button>
      <button class="button" type="button" data-location-confirm disabled>이 위치 선택</button>
    </div>`;
  document.body.append(dialog);
  const status = dialog.querySelector('[data-location-status]');
  const confirm = dialog.querySelector('[data-location-confirm]');
  const search = dialog.querySelector('[data-location-search]');
  const fields = ['latitude', 'longitude'].map((name) => {
    const input = document.createElement('input');
    input.type = 'hidden';
    input.name = name;
    form.append(input);
    return input;
  });
  let map;
  let marker;
  let sdk;
  let selected;
  let saved;
  let addressInfo;
  let searchVersion = 0;
  let unavailable = false;

  window.addEventListener('eum:maps-unavailable', () => {
    unavailable = true;
    searchVersion++;
    search.disabled = true;
    confirm.disabled = true;
    status.textContent = '지도 API 키의 사용 권한을 확인해 주세요. 상세 장소를 입력해서 등록할 수 있어요.';
  });

  function select(point) {
    if (unavailable) return;
    selected = point;
    addressInfo = null;
    marker.setPosition(point);
    marker.setVisible(true);
    confirm.disabled = false;
    status.textContent = '이 위치를 등록할 수 있어요.';
  }

  async function selectOnMap(point) {
    const version = ++searchVersion;
    select(point);
    try {
      const { results } = await new sdk.Geocoder().geocode({ location: point, language: 'ko', region: 'KR' });
      if (version === searchVersion && results.length) {
        addressInfo = results[0];
        status.textContent = addressInfo.formatted_address;
      }
    } catch { /* 지도에서 선택한 좌표는 주소 검색과 별개로 쓰입니다. */ }
  }

  async function geocodeAddress(address) {
    const maps = await EumMaps.load();
    const { results } = await new maps.Geocoder().geocode({ address, region: 'KR' });
    return results[0]?.geometry.location.toJSON();
  }

  open.addEventListener('click', async () => {
    dialog.showModal();
    if (unavailable) return;
    if (!map) {
      status.textContent = '지도를 불러오고 있어요.';
      try {
        sdk = await EumMaps.load();
        if (!dialog.open || unavailable) return;
        map = new sdk.Map(dialog.querySelector('[data-location-map]'), {
          center: EumMaps.center, zoom: 14, streetViewControl: false, mapTypeControl: false,
        });
        marker = new sdk.Marker({ map, visible: false, draggable: true });
        marker.addListener('dragend', ({ latLng }) => selectOnMap(latLng.toJSON()));
        map.addListener('click', ({ latLng }) => selectOnMap(latLng.toJSON()));
      } catch (error) { status.textContent = error.message; return; }
    }
    search.disabled = false;
    if (saved) { select(saved); map.panTo(saved); }
    else {
      selected = null;
      marker.setVisible(false);
      confirm.disabled = true;
      status.textContent = '지도에서 지점을 선택하거나 입력한 주소를 찾아보세요.';
    }
  });

  search.addEventListener('click', async () => {
    const address = [form.elements.province.value, form.elements.district.value, place.value.trim()].filter(Boolean).join(' ');
    if (!address) { status.textContent = '등록 화면에서 지역이나 상세 장소를 입력해 주세요.'; return; }
    const version = ++searchVersion;
    status.textContent = '주소를 찾고 있어요.';
    try {
      const point = await geocodeAddress(address);
      if (version !== searchVersion) return;
      if (!point) throw new Error('NO_RESULT');
      select(point);
      map.panTo(point);
      map.setZoom(16);
    } catch {
      if (version === searchVersion) status.textContent = '주소를 찾지 못했어요. 지도에서 직접 선택해 주세요.';
    }
  });

  confirm.addEventListener('click', () => {
    if (addressInfo) {
      const part = (type) => addressInfo.address_components?.find((entry) => entry.types.includes(type))?.long_name;
      const province = form.elements.province;
      const provinceName = part('administrative_area_level_1');
      if (!province.value && provinceName) {
        province.value = [...province.options].find((option) => option.value.startsWith(provinceName))?.value ?? '';
      }
      if (!form.elements.district.value) {
        form.elements.district.value = part('sublocality_level_1') || part('locality') || '';
      }
      if (!place.value) place.value = addressInfo.formatted_address.replace(/^대한민국\s*/, '').slice(0, 255);
    }
    saved = selected;
    fields[0].value = saved.lat.toFixed(7);
    fields[1].value = saved.lng.toFixed(7);
    open.lastChild.textContent = ' 지도 위치 변경';
    dialog.close();
  });
  dialog.querySelector('[data-location-close]').addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => { searchVersion++; });
  form.addEventListener('eum:location-loaded', () => {
    if (fields.every((field) => field.value)) {
      saved = { lat: Number(fields[0].value), lng: Number(fields[1].value) };
      open.lastChild.textContent = ' 지도 위치 변경';
    }
  });
  for (const input of [form.elements.province, form.elements.district, place]) {
    input.addEventListener('input', () => {
      saved = null;
      fields.forEach((field) => { field.value = ''; });
      open.lastChild.textContent = ' 지도에서 선택';
    });
  }

  window.EumItemLocation = {
    async fillCoordinates(data) {
      const location = (data.get(place.name) || '').trim();
      if (data.get('latitude') || !location) return;
      let timer;
      const timeout = new Promise((resolve) => { timer = setTimeout(resolve, 6000); });
      const address = [data.get('province'), data.get('district'), location].filter(Boolean).join(' ');
      try {
        const point = await Promise.race([geocodeAddress(address), timeout]);
        if (point && !unavailable) {
          data.set('latitude', point.lat.toFixed(7));
          data.set('longitude', point.lng.toFixed(7));
        }
      } catch { /* 주소로 찾지 못해도 텍스트로 등록할 수 있습니다. */ }
      finally { clearTimeout(timer); }
    },
  };
})();
