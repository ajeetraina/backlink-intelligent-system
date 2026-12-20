// Applies the saved theme before first paint to avoid a light/dark flash.
try {
  var t = localStorage.getItem("bis.theme");
  if (t === "dark" || (!t && window.matchMedia("(prefers-color-scheme: dark)").matches)) {
    document.documentElement.classList.add("dark");
  }
} catch (e) {}
