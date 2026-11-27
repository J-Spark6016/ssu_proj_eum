(() => {
  const status = document.querySelector('#account-status');
  const content = document.querySelector('#account-content');

  async function loadAccount() {
    status.textContent = '로그인 상태를 확인하고 있어요.';
    status.hidden = false;
    content.hidden = true;
    const result = await EumAuth.me();
    if (!result.ok) {
      if (result.code === 'NOT_LOGGED_IN') {
        const next = location.pathname + location.search + location.hash;
        location.replace('../auth/login.html?next=' + encodeURIComponent(next));
        return;
      }
      status.textContent = result.message || '로그인 상태를 확인하지 못했어요. 잠시 후 다시 시도해주세요.';
      const retry = document.createElement('button');
      retry.type = 'button'; retry.className = 'button mypage-small-button'; retry.textContent = '다시 시도';
      retry.addEventListener('click', loadAccount);
      status.append(' ', retry);
      return;
    }
    const user = result.user;
    document.querySelectorAll('[data-user-name]').forEach(el => { el.textContent = user.nickname || user.loginId; });
    document.querySelectorAll('[data-user-avatar]').forEach(el => { el.textContent = Array.from(user.nickname || user.loginId || '?')[0].toUpperCase(); });
    status.hidden = true;
    content.hidden = false;
  }

  document.querySelectorAll('[data-account-form]').forEach(form => {
    form.addEventListener('submit', async event => {
      event.preventDefault();
      const message = form.querySelector('[role="status"]');
      const button = form.querySelector('button[type="submit"]');
      const current = form.elements.currentPassword.value;
      const next = form.elements.newPassword.value;
      if (!current || !next || next !== form.elements.confirmPassword.value) {
        message.textContent = '현재 비밀번호와 새 비밀번호 확인을 확인해주세요.';
        return;
      }
      button.disabled = true;
      message.textContent = '변경하고 있어요.';
      const result = await EumAuth.changePassword(current, next);
      button.disabled = false;
      if (result.ok) {
        form.reset();
        message.textContent = '비밀번호를 변경했어요.';
      } else if (result.code === 'NOT_LOGGED_IN') {
        message.textContent = '로그인 세션이 만료됐어요. 다시 로그인해주세요.';
        const link = document.createElement('a'); link.href = '../auth/login.html?next=' + encodeURIComponent(location.pathname + location.hash); link.textContent = ' 로그인';
        message.append(link);
      } else {
        message.textContent = result.message;
      }
    });
  });
  const withdrawButton = document.querySelector('[data-withdraw]');
  const dialog = document.querySelector('#withdraw-dialog');
  const withdrawForm = document.querySelector('#withdraw-form');
  const withdrawMessage = document.querySelector('#withdraw-message');
  withdrawButton.addEventListener('click', () => { dialog.showModal(); });
  dialog.addEventListener('close', () => { withdrawForm.reset(); withdrawMessage.textContent = ''; withdrawButton.focus(); });
  document.querySelector('[data-withdraw-cancel]').addEventListener('click', () => { if (!withdrawForm.querySelector('button[type="submit"]').disabled) dialog.close(); });
  dialog.addEventListener('cancel', event => { if (withdrawForm.querySelector('button[type="submit"]').disabled) event.preventDefault(); });
  withdrawForm.addEventListener('submit', async event => {
    event.preventDefault();
    const password = withdrawForm.elements.password.value;
    if (!password) { withdrawMessage.textContent = '비밀번호를 입력해주세요.'; return; }
    const submit = withdrawForm.querySelector('button[type="submit"]');
    submit.disabled = true; withdrawMessage.textContent = '탈퇴 처리 중이에요.';
    const result = await EumAuth.withdraw(password);
    submit.disabled = false;
    if (result.ok) location.assign('../home/index.html');
    else withdrawMessage.textContent = result.code === 'NOT_LOGGED_IN' ? '로그인 세션이 만료됐어요. 다시 로그인해주세요.' : result.message;
  });
  loadAccount();
})();
