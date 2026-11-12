const toggle = document.querySelector(".menu-toggle");
const menu = document.querySelector("#header-menu");
const registerNav = document.querySelector(".register-nav");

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

