const toggle = document.querySelector(".menu-toggle");
const menu = document.querySelector("#header-menu");
const registerNav = document.querySelector(".register-nav");

for (const select of document.querySelectorAll('[data-item-sort]')) {
  const initial = new URLSearchParams(location.search).get('sort');
  if ([...select.options].some(option => option.value === initial)) select.value = initial;
  select.addEventListener('change', () => {
    const url = new URL(location.href);
    if (select.value === 'latest') url.searchParams.delete('sort');
    else url.searchParams.set('sort', select.value);
    history.replaceState(null, '', url);
  });
}

if (registerNav) {
  document.addEventListener("click", (event) => {
    if (!registerNav.contains(event.target)) {
      registerNav.open = false;
    }
  });
  registerNav.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && registerNav.open) {
      event.stopPropagation();
      registerNav.open = false;
      registerNav.querySelector("summary").focus();
    }
  });
}
if (toggle && menu) {
  const mobile = window.matchMedia("(max-width: 760px)");
  const setOpen = (open) => {
    toggle.setAttribute("aria-expanded", String(open));
    menu.classList.toggle("is-collapsed", mobile.matches && !open);
  };
  const sync = () => {
    toggle.hidden = !mobile.matches;
    setOpen(!mobile.matches);
  };
  toggle.addEventListener("click", () => setOpen(toggle.getAttribute("aria-expanded") !== "true"));
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && mobile.matches && toggle.getAttribute("aria-expanded") === "true") {
      setOpen(false);
      toggle.focus();
    }
  });
  mobile.addEventListener("change", sync);
  sync();
}

