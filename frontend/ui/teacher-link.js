// Acceso "Soy maestro →" en el encabezado de Axo.html, separado del menú del
// alumno (el menú principal es solo para quien aprende). Lleva a maestro.html.
// Se agrega como último hijo del encabezado, sin mover nodos de React. Si React
// vuelve a pintar el encabezado, el acceso se agrega de nuevo.
(() => {
  function ensure() {
    const header = document.querySelector(".header-content");
    if (!header || header.querySelector(".teacher-entry")) return;
    const a = document.createElement("a");
    a.href = "maestro.html";
    a.className = "teacher-entry";
    a.textContent = "Soy maestro →";
    header.append(a);
  }
  function start() {
    ensure();
    new MutationObserver(ensure).observe(document.getElementById("app") || document.body, { childList: true, subtree: true });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
