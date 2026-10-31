const signupForm = document.querySelector('.signup-form');
const signupId = document.querySelector('#signup-id');
const signupPassword = document.querySelector('#signup-password');
const signupConfirm = document.querySelector('#signup-confirm');
const touched = new Set();
const validId = (value) => /^(?=.*[a-z])(?=.*\d)[a-z\d]{6,20}$/.test(value);
const validPassword = (value) => value.length >= 8 && value.length <= 20 && /[a-zA-Z]/.test(value) && /\d/.test(value) && /[^a-zA-Z\d\s]/.test(value) && !/\s/.test(value);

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
    feedback(input, valid ? '' : '아이디를 입력해주세요.');
    return valid;
  }
  if (input === signupPassword) {
    const valid = validPassword(value);
    feedback(input, valid ? '' : '비밀번호를 입력해주세요.');
    return valid;
  }
  const valid = value === signupPassword.value && validPassword(signupPassword.value);
  feedback(input, valid ? '비밀번호가 일치합니다.' : '비밀번호가 일치하지 않거나 입력 조건을 충족하지 않습니다.', valid);
  return valid;
}

for (const input of [signupId, signupPassword, signupConfirm]) {
  input.addEventListener('blur', () => { touched.add(input); validate(input); });
  input.addEventListener('input', () => {
    if (touched.has(input)) validate(input);
    if (input === signupPassword && touched.has(signupConfirm)) validate(signupConfirm);
  });
}
document.querySelector('#check-id').addEventListener('click', () => {
  touched.add(signupId);
  if (!validate(signupId)) {
    signupId.focus();
    return;
  }
  // TODO: 중복 확인 API 연동. 응답에 따라 feedback()으로 문구를 설정하고 hidden을 해제
  // 사용 가능 시: feedback(signupId, '사용 가능한 아이디입니다.', true);
  // 중복 시: feedback(signupId, '이미 사용 중인 아이디입니다.');
});
document.querySelectorAll('.signup-page .password-toggle').forEach((button) => {
  button.addEventListener('click', () => {
    const input = document.getElementById(button.getAttribute('aria-controls'));
    const visible = input.type === 'password';
    input.type = visible ? 'text' : 'password';
    button.querySelector('img').src = visible
      ? '../../static/icons/eye.svg' : '../../static/icons/login-eye-off.svg';
    button.setAttribute('aria-pressed', String(visible));
    button.setAttribute('aria-label', `${input === signupConfirm ? '비밀번호 확인' : '비밀번호'} ${visible ? '숨기기' : '표시'}`);
  });
});
signupForm.addEventListener('submit', (event) => {
  event.preventDefault();
  const invalid = [signupId, signupPassword, signupConfirm].filter((input) => { touched.add(input); return !validate(input); });
  if (invalid.length) {
    invalid[0].focus();
    return;
  }
  // TODO: 회원가입 API 연동. 실제 오류 응답 시 해당 입력란에 feedback()을 호출해 hidden을 해제
  // TODO: 회원가입 성공 시 가입 완료 화면으로 이동
});
