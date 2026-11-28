// Escena de Inicio: la mascota cambia de pose y de mensaje según el avance
// del diagnóstico (como en el diseño de referencia).
//
// - Sin empezar: "¡Hola! Soy Axo…" ↔ "¿Por dónde empezamos hoy?"
// - A medias: "¡Vas muy bien! Llevas N de 17" ↔ "¿Seguimos donde te quedaste?"
// - Casi al final: "¡Ya casi terminas! ¡Sigue así!" ↔ "Analizando tus respuestas…"
//
// Con el ajolote usa las poses de mascots/axolotl/poses/. Con jaguar o quetzal
// usa sus cuatro estados. Los mensajes rotan cada 4.5 s; un clic pasa al siguiente.
(() => {
  const ASSETS = new URL("../mascots/", document.currentScript?.src || location.href).href;
  const TOTAL = 17;
  const NAMES = { axolotl: "Axo", jaguar: "Jaguar", quetzal: "Quetzal" };
  // Pose del ajolote -> estado equivalente para las otras mascotas.
  const FALLBACK = { saludo: "idle", curioso: "thinking", analizando: "thinking", animando: "celebrate", idea: "celebrate", leyendo: "idle" };

  function mascot() {
    try {
      const v = localStorage.getItem("axo.mascot.v1");
      return v in NAMES ? v : "axolotl";
    } catch {
      return "axolotl";
    }
  }
  function answered() {
    try {
      return (JSON.parse(localStorage.getItem("axo.learning.v1") || "{}").answers || []).length;
    } catch {
      return 0;
    }
  }
  function script() {
    const n = answered();
    const m = mascot();
    const hola = m === "axolotl" ? "¡Hola! Soy Axo. ¡Estoy feliz de ayudarte!" : `¡Hola! Soy ${NAMES[m]}, tu compañero. ¡Estoy feliz de ayudarte!`;
    if (n === 0) {
      return [
        ["saludo", hola],
        ["curioso", "¿Por dónde empezamos hoy?"],
        ["leyendo", "Primero, un diagnóstico corto para conocerte."],
      ];
    }
    if (n < 12) {
      return [
        ["animando", `¡Vas muy bien! Llevas ${n} de ${TOTAL}.`],
        ["curioso", "¿Seguimos donde te quedaste?"],
      ];
    }
    return [
      ["animando", "¡Ya casi terminas! ¡Sigue así!"],
      ["analizando", `Faltan ${TOTAL - n}. Analizando tus respuestas…`],
    ];
  }
  function src(pose) {
    const m = mascot();
    return m === "axolotl" ? `${ASSETS}axolotl/poses/${pose}.svg` : `${ASSETS}${m}/${FALLBACK[pose] || "idle"}.svg`;
  }

  let timer = null;
  let step = 0;

  function render(scene) {
    const lines = script();
    const [pose, text] = lines[step % lines.length];
    const img = scene.querySelector("img");
    const cap = scene.querySelector("figcaption");
    const url = src(pose);
    if (img.dataset.src !== url) {
      img.dataset.src = url;
      img.src = url;
    }
    img.alt = `${NAMES[mascot()]}: ${text}`;
    cap.classList.remove("in");
    void cap.offsetWidth;
    cap.textContent = text;
    cap.classList.add("in");
  }

  function mount() {
    const stage = document.querySelector('.hero[aria-labelledby="guided-title"] .mascot-stage');
    if (!stage) {
      clearInterval(timer);
      timer = null;
      return;
    }
    if (stage.querySelector(".axo-scene")) return;
    stage.dataset.axoScene = "1";
    const scene = document.createElement("figure");
    scene.className = "axo-scene";
    scene.innerHTML = `<img alt=""><figcaption></figcaption>`;
    scene.tabIndex = 0;
    scene.title = "Toca para ver otro mensaje";
    const next = () => {
      step++;
      render(scene);
    };
    scene.addEventListener("click", next);
    scene.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        next();
      }
    });
    stage.append(scene);
    step = 0;
    render(scene);
    clearInterval(timer);
    timer = setInterval(() => {
      if (!scene.isConnected) return clearInterval(timer);
      next();
    }, 4500);
  }

  function start() {
    mount();
    new MutationObserver(() => mount()).observe(document.getElementById("app") || document.body, { childList: true, subtree: true });
    // Si cambian de mascota con el botón "Compañero", la escena se actualiza.
    addEventListener("storage", () => document.querySelector(".axo-scene") && render(document.querySelector(".axo-scene")));
    document.addEventListener("click", (e) => {
      if (e.target.closest(".mascot-picker [role=menu] button")) {
        setTimeout(() => {
          const s = document.querySelector(".axo-scene");
          if (s) render(s);
        }, 50);
      }
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
