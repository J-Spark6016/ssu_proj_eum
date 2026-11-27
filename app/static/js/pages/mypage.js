(() => {
  const status = document.querySelector('#mypage-status');
  const content = document.querySelector('#mypage-content');
  const categoryIcons = { '지갑': 'wallet', '휴대폰': 'phone', '이어폰': 'headphones', '가방': 'bag', '우산': 'umbrella', '의류': 'clothes', '기타': 'other' };
  function icon(name, className) {
    const img = document.createElement('img');
    img.src = `../../static/icons/mypage-${name}.svg`;
    img.alt = ''; img.width = 28; img.height = 28;
    if (className) img.className = className;
    return img;
  }
  async function loadPosts() {
    const state = document.querySelector('[data-post-state]');
    const list = document.querySelector('[data-post-list]');
    const count = document.querySelector('[data-post-count]');
    state.hidden = false; list.hidden = true; count.textContent = ''; state.textContent = '작성한 글을 불러오고 있어요.';
    const result = await EumItems.list({ mine: 1 });
    if (!result.ok) { showLoadError(state, result, loadPosts); return; }
    count.textContent = result.items.length >= 200 ? '200건 이상' : `${result.items.length}건`;
    if (!result.items.length) {
      state.replaceChildren();
      const title = document.createElement('strong'); title.textContent = '아직 작성한 글이 없어요';
      const help = document.createElement('span'); help.textContent = '잃어버렸거나 발견한 물건을 등록해 보세요.';
      const link = document.createElement('a'); link.className = 'button mypage-small-button'; link.href = '../items/register-lost.html'; link.textContent = '분실·습득 등록';
      state.append(title, help, link); return;
    }
    state.hidden = true; list.hidden = false; list.replaceChildren();
    result.items.forEach(item => {
      const row = document.createElement('li'); row.className = 'mypage-post';
      const badge = document.createElement('span'); badge.className = 'mypage-item-icon'; badge.append(icon(categoryIcons[item.category] || 'other'));
      const info = document.createElement('div'); info.className = 'mypage-post-info';
      const title = document.createElement('strong');
      const detailLink = document.createElement('a'); detailLink.href = EumItems.detailUrl(item.id); detailLink.textContent = item.title || '';
      title.append(detailLink); row.dataset.postId = item.id;
      const detail = document.createElement('small');
      detail.textContent = [item.type === 'lost' ? '분실물' : '습득물', item.placeName || item.locationDetail, (item.foundAt || '').slice(0, 10).replaceAll('-', '.')].filter(Boolean).join(' · ');
      info.append(title, detail);
      const status = document.createElement('span'); status.className = 'mypage-post-status'; status.textContent = ({ '분실신고': '찾는 중', '보관중': '보관 중', '반환완료': '반환 완료', '찾기완료': '찾기 완료' })[item.status] || item.status || '';
      if (item.status === '분실신고') status.classList.add('is-searching');
      const edit = document.createElement('a'); edit.className = 'mypage-post-edit'; edit.href = `../items/${item.type === 'lost' ? 'register-lost.html' : 'register.html'}?edit=${encodeURIComponent(item.id)}`; edit.textContent = '글 수정';
      row.append(badge, info, status, edit); list.append(row);
    });
  }
  async function loadRoutes() {
    const state = document.querySelector('[data-route-state]');
    const list = document.querySelector('[data-route-list]');
    const count = document.querySelector('[data-route-count]');
    const manageLink = document.querySelector('[data-route-manage]');
    manageLink.hidden = true;
    state.hidden = false; list.hidden = true; count.textContent = ''; state.textContent = '경로를 불러오고 있어요.';
    const result = await EumRoutes.list();
    if (!result.ok) { showLoadError(state, result, loadRoutes); return; }
    count.textContent = `${result.routes.length}개`;
    list.replaceChildren();
    if (!result.routes.length) {
      state.replaceChildren();
      const title = document.createElement('strong'); title.textContent = '저장한 이동 경로가 없어요';
      const help = document.createElement('span'); help.textContent = '자주 다니는 길을 저장하고 주변 물건을 찾아보세요.';
      const link = document.createElement('a'); link.className = 'button mypage-small-button'; link.href = '../home/index.html#journey-open'; link.textContent = '지도에서 경로 찾기';
      state.append(title, help, link);
      return;
    }
    state.hidden = true;
    list.hidden = false;
    result.routes.forEach(route => {
      const row = document.createElement('li'); row.dataset.routeId = route.id; row.className = 'mypage-route';
      const graphic = icon('route'); const info = document.createElement('div');
      const name = document.createElement('strong'); name.textContent = route.name;
      const date = document.createElement('small');
      date.textContent = `${new Date(route.rangeStart).toLocaleDateString('ko-KR')} ~ ${new Date(route.rangeEnd).toLocaleDateString('ko-KR')}`;
      info.append(name, date); row.append(graphic, info); list.append(row);
    });
    manageLink.hidden = false;
  }
  function showLoadError(state, result, retryLoad) {
    state.textContent = result.code === 'NOT_LOGGED_IN' ? '로그인 세션이 만료됐어요. 다시 로그인해주세요.' : (result.message || '정보를 확인하지 못했어요.');
    if (result.code === 'NOT_LOGGED_IN') {
      const link = document.createElement('a'); link.href = '../auth/login.html?next=' + encodeURIComponent(location.pathname + location.search); link.textContent = '로그인';
      state.append(link);
    } else {
      const retry = document.createElement('button'); retry.type = 'button'; retry.className = 'button mypage-small-button';
      retry.textContent = '다시 시도'; retry.addEventListener('click', retryLoad); state.append(retry);
    }
  }
  async function loadInquiries() {
    const state = document.querySelector('[data-inquiry-state]');
    const list = document.querySelector('[data-inquiry-list]');
    state.hidden = false; list.hidden = true; state.textContent = '문의 내역을 불러오고 있어요.';
    const result = await EumItems.myInquiries();
    if (!result.ok) {
      showLoadError(state, result, loadInquiries);
      return;
    }
    list.replaceChildren();
    if (!result.inquiries.length) {
      state.textContent = '아직 보낸 문의가 없어요.';
      return;
    }
    result.inquiries.forEach(inquiry => {
      const row = document.createElement('li'); row.dataset.inquiryId = inquiry.id;
      const link = document.createElement('a'); link.href = EumItems.detailUrl(inquiry.itemId);
      const title = document.createElement('strong'); title.textContent = inquiry.title;
      const detail = document.createElement('small'); detail.textContent = inquiry.reply ? '답변 도착' : '답변 대기';
      link.append(title, detail); row.append(link); list.append(row);
    });
    state.hidden = true; list.hidden = false;
  }
  async function loadAccount() {
    status.hidden = false;
    status.textContent = '로그인 상태를 확인하고 있어요.';
    content.hidden = true;
    const result = await EumAuth.me();
    if (!result.ok) {
      if (result.code === 'NOT_LOGGED_IN') {
        location.replace('../auth/login.html?next=' + encodeURIComponent(location.pathname + location.search + location.hash));
        return;
      }
      status.textContent = result.message || '로그인 상태를 확인하지 못했어요. 잠시 후 다시 시도해주세요.';
      const retry = document.createElement('button');
      retry.type = 'button'; retry.className = 'button mypage-small-button'; retry.textContent = '다시 시도';
      retry.addEventListener('click', loadAccount); status.append(' ', retry);
      return;
    }
    const user = result.user;
    document.querySelector('[data-user-name]').textContent = user.nickname || user.loginId;
    document.querySelector('[data-user-avatar]').textContent = Array.from(user.nickname || user.loginId || '?')[0].toUpperCase();
    loadPosts();
    status.hidden = true;
    content.hidden = false;
    loadRoutes();
    loadInquiries();
  }
  loadAccount();
})();
