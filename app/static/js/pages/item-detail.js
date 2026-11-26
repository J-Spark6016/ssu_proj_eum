(() => {
  const body = document.querySelector('[data-detail-body]');
  const message = document.querySelector('[data-detail-message]');
  const id = new URLSearchParams(location.search).get('id');

  function show(field, value) {
    body.querySelector(`[data-detail="${field}"]`).textContent = value || '—';
  }

  function isResolved(status) { return ['resolved', '반환완료', '찾기완료'].includes(status); }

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
      show('status', response.status);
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
    show('category', `${lost ? '분실물' : '습득물'} · ${item.category}`);
    show('status', item.status);
    show('date-label', lost ? '분실일' : '습득일');
    show('date', item.foundAt.slice(0, 10));
    show('region', [item.province, item.district].filter(Boolean).join(' '));
    show('place-label', lost ? '분실 장소' : '보관 장소');
    show('place', item.placeName);
    if (!lost && item.locationDetail && item.locationDetail !== item.placeName) {
      body.querySelector('[data-discovery]').hidden = false;
      show('location', item.locationDetail);
    }
    show('description', item.description || '등록된 특징이 없어요.');
    const photos = body.querySelector('[data-detail-photos]');
    for (const url of item.photoUrls) {
      const photo = document.createElement('img');
      photo.alt = `${item.title} 사진 ${photos.childElementCount + 1}`;
      photo.loading = 'lazy';
      photo.addEventListener('error', () => { photo.remove(); photos.hidden = !photos.childElementCount; });
      photo.src = url;
      photos.append(photo);
    }
    photos.hidden = !photos.childElementCount;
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
