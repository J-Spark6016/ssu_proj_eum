const signupForm = document.querySelector('.signup-form');
const signupId = document.querySelector('#signup-id');
const signupPassword = document.querySelector('#signup-password');
const signupConfirm = document.querySelector('#signup-confirm');
const checkIdButton = document.querySelector('#check-id');
const submitButton = signupForm.querySelector('.login-submit');
const submitLabel = submitButton.textContent;
const formError = document.querySelector('#signup-form-error');
const touched = new Set();

// 서버(app/services/auth_service.py)와 같은 규칙입니다. 바꿀 때는 두 곳을 함께 바꿔주세요.
const validId = (value) => /^(?=.*[a-z])(?=.*\d)[a-z\d]{6,20}$/.test(value);
const validPassword = (value) => value.length >= 8 && value.length <= 20 && /[a-zA-Z]/.test(value) && /\d/.test(value) && /[^a-zA-Z\d\s]/.test(value) && !/\s/.test(value);
const ID_RULE_MESSAGE = '영문 소문자와 숫자를 섞어 6~20자로 입력해주세요.';
const PASSWORD_RULE_MESSAGE = '영문, 숫자, 특수문자를 모두 포함해 8~20자로 입력해주세요. (공백 제외)';

// 중복 확인을 통과한 아이디. 아이디를 고치면 다시 확인해야 합니다.
let checkedId = null;

function feedback(input, message, success = false) {
  const output = document.querySelector(`#${input.id}-feedback`);
  output.textContent = message;
  output.hidden = !message;
  output.classList.toggle('is-success', success);
  if (message && !success) input.setAttribute('aria-invalid', 'true');
  else input.removeAttribute('aria-invalid');
  if (message && success) input.dataset.valid = 'true';
  else delete input.dataset.valid;
}

function validate(input) {
  const value = input.value;
  if (!value) {
    feedback(input, input === signupId ? '아이디를 입력해주세요.' : input === signupPassword ? '비밀번호를 입력해주세요.' : '비밀번호를 다시 입력해주세요.');
    return false;
  }
  if (input === signupId) {
    const valid = validId(value);
    if (!valid) feedback(input, ID_RULE_MESSAGE);
    else if (checkedId === value) feedback(input, '사용 가능한 아이디입니다.', true);
    else feedback(input, '');
    return valid;
  }
  if (input === signupPassword) {
    const valid = validPassword(value);
    feedback(input, valid ? '' : PASSWORD_RULE_MESSAGE);
    return valid;
  }
  const valid = value === signupPassword.value && validPassword(signupPassword.value);
  feedback(input, valid ? '비밀번호가 일치합니다.' : '비밀번호가 일치하지 않거나 입력 조건을 충족하지 않습니다.', valid);
  return valid;
}

for (const input of [signupId, signupPassword, signupConfirm]) {
  input.addEventListener('blur', () => { touched.add(input); validate(input); });
  input.addEventListener('input', () => {
    formError.hidden = true;
    if (input === signupId && checkedId !== null && input.value !== checkedId) checkedId = null;
    if (touched.has(input)) validate(input);
    if (input === signupPassword && touched.has(signupConfirm)) validate(signupConfirm);
  });
}

// ── 아이디 중복 확인 ──────────────────────────────────────────
checkIdButton.addEventListener('click', async () => {
  touched.add(signupId);
  if (!validate(signupId)) {
    signupId.focus();
    return;
  }
  const id = signupId.value;
  checkIdButton.disabled = true;
  const result = await EumAuth.checkId(id);
  checkIdButton.disabled = false;
  if (signupId.value !== id) return; // 확인하는 사이 아이디를 고쳤으면 결과를 버립니다.

  if (!result.ok) {
    feedback(signupId, result.message);
    return;
  }
  if (result.available) {
    checkedId = id;
    feedback(signupId, '사용 가능한 아이디입니다.', true);
  } else {
    checkedId = null;
    feedback(signupId, '이미 사용 중인 아이디입니다.');
    signupId.focus();
  }
});

// ── 비밀번호 표시/숨김 ─────────────────────────────────────────
document.querySelectorAll('.signup-page .password-toggle').forEach((button) => {
  button.addEventListener('click', () => {
    const input = document.getElementById(button.getAttribute('aria-controls'));
    const visible = input.type === 'password';
    input.type = visible ? 'text' : 'password';
    const icon = button.querySelector("img");
    icon.dataset.themeLight = visible ? "../../static/icons/eye.svg" : "../../static/icons/login-eye-off.svg";
    icon.dataset.themeDark = icon.dataset.themeLight.replace(".svg", "-dark.svg");
    icon.src = icon.dataset.themeLight;
    if (window.EUMTheme) EUMTheme.sync();
    button.setAttribute('aria-pressed', String(visible));
    button.setAttribute('aria-label', `${input === signupConfirm ? '비밀번호 확인' : '비밀번호'} ${visible ? '숨기기' : '표시'}`);
  });
});

function setLoading(loading) {
  submitButton.disabled = loading;
  submitButton.textContent = loading ? '가입 중…' : submitLabel;
  signupForm.setAttribute('aria-busy', String(loading));
}

// 서버 오류 코드 → 오류를 표시할 입력란
const FIELD_BY_CODE = {
  INVALID_LOGIN_ID: signupId,
  DUPLICATE_LOGIN_ID: signupId,
  INVALID_PASSWORD: signupPassword,
};

// 입력란에서 바로 버튼을 누르면 blur 검사 문구가 생기며 버튼이 밀려 클릭이 빗나갑니다.
// 마우스를 누를 때 포커스 이동을 막아 버튼 위치를 고정합니다. (검사는 제출할 때 어차피 전부 다시 합니다)
submitButton.addEventListener('mousedown', (event) => event.preventDefault());

// ── 가입 제출 ─────────────────────────────────────────────────
signupForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (submitButton.disabled) return;

  const invalid = [signupId, signupPassword, signupConfirm].filter((input) => { touched.add(input); return !validate(input); });
  if (invalid.length) {
    invalid[0].focus();
    return;
  }
  if (checkedId !== signupId.value) {
    feedback(signupId, '아이디 중복 확인을 해주세요.');
    signupId.focus();
    return;
  }

  formError.hidden = true;
  setLoading(true);
  const result = await EumAuth.signup(signupId.value, signupPassword.value);

  if (result.ok) {
    // 로그인 화면에서 가입 완료 안내를 띄우고 아이디를 채워 넣습니다.
    try { sessionStorage.setItem('eum.joinedLoginId', result.user.loginId); } catch { /* 무시 */ }
    location.assign('login.html');
    return;
  }

  setLoading(false);
  const field = FIELD_BY_CODE[result.code];
  if (field) {
    if (field === signupId) checkedId = null;
    feedback(field, result.message);
    field.focus();
  } else {
    formError.textContent = result.message;
    formError.hidden = false;
  }
});
