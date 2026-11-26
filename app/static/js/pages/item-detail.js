(() => {
  const body = document.querySelector('[data-detail-body]');
  const message = document.querySelector('[data-detail-message]');
  const id = new URLSearchParams(location.search).get('id');
  const back = document.querySelector('[data-detail-back]');
  if (document.referrer) {
    const previous = new URL(document.referrer);
    if (previous.origin === location.origin && /\/(items\/(list|search)|map\/index)\.html$/.test(previous.pathname)) {
      back.href = previous.href;
      if (previous.pathname.endsWith('/map/index.html')) back.lastChild.textContent = ' 지도로 돌아가기';
      back.addEventListener('click', (event) => {
        if (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        const navigation = window.navigation;
        const priorEntry = navigation?.entries()[navigation.currentEntry.index - 1];
        if (priorEntry?.url !== previous.href) return;
        event.preventDefault();
        history.back();
      });
    }
  }

  function show(field, value) {
    body.querySelector(`[data-detail="${field}"]`).textContent = value || '—';
  }

  function isResolved(status) { return ['resolved', '반환완료', '찾기완료'].includes(status); }

  function showStatus(status) {
    const labels = { '보관중': '보관 중', '분실신고': '분실 신고', '반환완료': '반환 완료', '찾기완료': '찾기 완료', resolved: '완료' };
    show('status', labels[status] || status);
  }

  function showPhotos(item) {
    const photo = body.querySelector('[data-detail-photo]');
    const strip = body.querySelector('[data-detail-thumbnails]');
    function select(button) {
      for (const thumb of strip.children) thumb.setAttribute('aria-pressed', String(thumb === button));
      photo.alt = button.getAttribute('aria-label');
      photo.src = button.dataset.url;
      photo.hidden = false;
    }
    for (const [index, url] of item.photoUrls.entries()) {
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.url = url;
      button.setAttribute('aria-label', `${item.title} 사진 ${index + 1}`);
      const thumbnail = document.createElement('img');
      thumbnail.alt = '';
      thumbnail.src = url;
      button.append(thumbnail);
      button.addEventListener('click', () => select(button));
      strip.append(button);
    }
    strip.hidden = strip.childElementCount < 2;
    photo.addEventListener('error', () => {
      strip.querySelector('[aria-pressed="true"]')?.remove();
      strip.hidden = strip.childElementCount < 2;
      if (strip.firstElementChild) select(strip.firstElementChild);
      else photo.hidden = true;
    });
    if (strip.firstElementChild) select(strip.firstElementChild);
  }

  async function enableManagement(item) {
    if (!(await EumItems.editable(id)).ok) return;
    const manage = body.querySelector('[data-detail-manage]');
    const status = manage.querySelector('[data-manage-status]');
    const resolve = manage.querySelector('[data-item-resolve]');
    const remove = manage.querySelector('[data-item-remove]');
    manage.querySelector('[data-item-edit]').href = `${item.type === 'lost' ? 'register-lost.html' : 'register.html'}?edit=${encodeURIComponent(id)}`;
    resolve.textContent = item.type === 'lost' ? '찾기 완료로 바꾸기' : '반환 완료로 바꾸기';
    resolve.hidden = isResolved(item.status);
    resolve.addEventListener('click', async () => {
      resolve.disabled = remove.disabled = true;
      const response = await EumItems.resolve(id);
      resolve.disabled = remove.disabled = false;
      if (!response.ok) { status.textContent = response.message; return; }
      showStatus(response.status);
      item.status = response.status;
      status.textContent = '처리 상태를 변경했어요.';
      resolve.hidden = true;
    });
    remove.addEventListener('click', async () => {
      if (!window.confirm('이 게시글과 첨부 사진을 삭제할까요?')) return;
      resolve.disabled = remove.disabled = true;
      const response = await EumItems.remove(id);
      if (response.ok) { location.assign('list.html?mine=1'); return; }
      resolve.disabled = remove.disabled = false;
      status.textContent = response.message;
    });
    manage.hidden = false;
  }

  function enableInquiries(item, loggedIn) {
    if (!item.hasOwner) return;
    const panel = body.querySelector('[data-detail-inquiries]');
    const status = panel.querySelector('[data-inquiry-status]');
    const list = panel.querySelector('[data-inquiry-list]');
    panel.hidden = false;
    if (!loggedIn) {
      if (isResolved(item.status)) { panel.hidden = true; return; }
      const login = panel.querySelector('[data-inquiry-login]');
      login.href = `../auth/login.html?next=${encodeURIComponent(location.pathname + location.search)}`;
      login.hidden = false;
      return;
    }

    function messageForm(label, action) {
      const form = document.querySelector('#item-inquiry-form').content.firstElementChild.cloneNode(true);
      const submit = form.querySelector('button');
      form.querySelector('[data-message-label]').textContent = label;
      submit.textContent = `${label} 보내기`;
      form.addEventListener('submit', async (event) => {
        event.preventDefault();
        submit.disabled = true;
        const response = await action(form.elements.message.value);
        submit.disabled = false;
        if (response.ok) { await refresh(); return; }
        status.textContent = response.message;
      });
      return form;
    }

    async function refresh() {
      const response = await EumItems.inquiries(id);
      if (!response.ok) { status.textContent = response.message; return; }
      list.replaceChildren();
      status.textContent = response.isOwner && !response.inquiries.length ? '받은 문의가 없어요.' : '';
      for (const inquiry of response.inquiries) {
        const section = document.createElement('section');
        const title = document.createElement('h3');
        const message = document.createElement('p');
        title.textContent = response.isOwner ? `${inquiry.senderName}님의 문의` : '내가 보낸 문의';
        message.textContent = inquiry.message;
        section.append(title, message);
        if (inquiry.reply) {
          const reply = document.createElement('p');
          reply.textContent = `답변 · ${inquiry.reply}`;
          section.append(reply);
        } else if (response.isOwner) {
          section.append(messageForm('답변', (text) => EumItems.reply(id, inquiry.id, text)));
        } else {
          const pending = document.createElement('p');
          pending.className = 'muted';
          pending.textContent = '작성자의 답변을 기다리고 있어요.';
          section.append(pending);
        }
        list.append(section);
      }
      if (!response.isOwner && !response.inquiries.length) {
        if (isResolved(item.status)) status.textContent = '처리가 완료된 물품이에요.';
        else list.append(messageForm('문의', (text) => EumItems.inquire(id, text)));
      }
    }

    refresh();
  }

  async function load() {
    const result = id && /^[1-9]\d*$/.test(id) ? await EumItems.detail(id) : null;
    if (!result?.ok) {
      message.textContent = result?.message || '물품을 찾을 수 없어요.';
      return;
    }
    const item = result.item;
    const lost = item.type === 'lost';
    document.title = `E:UM · ${item.title}`;
    show('title', item.title);
    show('category', item.category);
    showStatus(item.status);
    show('date-label', lost ? '분실일' : '습득일');
    show('date', item.foundAt.slice(0, 10).replaceAll('-', '.'));
    const region = [item.province, item.district].filter(Boolean).join(' ');
    const placeLabel = lost ? '분실 장소' : '보관 장소';
    show('region', region);
    show('place-label', placeLabel);
    show('place', item.placeName);
    show('location', item.locationDetail || region);
    body.querySelector('[data-discovery]').hidden = lost;
    show('location-heading', placeLabel);
    show('place-action', placeLabel + ' 확인');
    show('location-name', item.placeName);
    show('location-summary', item.placeName);
    const mapLink = body.querySelector('[data-map-link]');
    if (Number.isFinite(item.lat) && Number.isFinite(item.lng)) {
      mapLink.href = EumItems.mapUrl(item.id);
      mapLink.textContent = lost ? '분실 장소 지도에서 보기' : '발견 장소 지도에서 보기';
      mapLink.hidden = false;
    }
    show('visit-note', lost ? '물건을 발견했다면 등록된 특징과 분실 장소를 확인해 주세요.' : '방문 전, 보관 장소에 수령 가능 여부를 확인해 주세요.');
    show('location-note', lost ? '작성자가 마지막으로 물건을 확인한 장소입니다.' : '보관 중인 분에게 먼저 문의해 주세요.\n현재 보관 여부와 수령 가능한 일정·장소를 확인한 뒤 방문해 주세요.');
    show('location-hint', lost ? '물품을 발견한 장소와 다를 수 있습니다.' : '등록된 위치와 실제 물품 수령 장소는 다를 수 있습니다. 정확한 수령 장소는 문의 시 확인해 주세요.');
    if (lost) {
      document.querySelector('[data-detail-intro]').textContent = '분실 장소와 물건의 특징을 확인해 주세요.';
      for (const element of body.querySelectorAll('[data-found-only]')) element.hidden = true;
    }
    if (item.description) {
      body.querySelector('[data-description]').hidden = false;
      show('description', item.description);
    }
    showPhotos(item);
    if (item.contact) {
      body.querySelector('[data-detail-contact]').hidden = false;
      show('contact', [item.contact.name, item.contact.phone, item.contact.email].filter(Boolean).join(' · '));
    }
    message.hidden = true;
    body.hidden = false;
    EumAuth.me().then(({ ok }) => {
      enableInquiries(item, ok);
      if (ok && item.hasOwner) enableManagement(item);
    });
  }

  load();
})();
