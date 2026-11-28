// Retroalimentación animada sobre Axo.html, sin tocar el bundle.
//
// 1. Reacción en la propia respuesta: la opción correcta se marca en verde con ✓
//    y un rebote; la incorrecta tiembla, se pone ámbar y dice "Intenta otra vez".
//    La señal es el evento "axo:reaction" que emite mascots/mascot-switcher.js
//    cuando la mascota cambia a celebrar o dar ánimos.
// 2. Celebración: al ganar XP aparece "+N XP" junto al contador; al subir de nivel,
//    confeti y un aviso con la mascota elegida celebrando.
// 3. Resultados del diagnóstico: barras por habilidad, resumen y confeti.
//
// Todo respeta prefers-reduced-motion (sin confeti ni movimiento).
(() => {
  const ASSETS = new URL("../mascots/", document.currentScript?.src || location.href).href;
  const reduceMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const MASCOT_NAMES = { axolotl: "Axo", jaguar: "Jaguar", quetzal: "Quetzal" };
  function currentMascot() {
    try {
      const v = localStorage.getItem("axo.mascot.v1");
      return v in MASCOT_NAMES ? v : "axolotl";
    } catch {
      return "axolotl";
    }
  }

  // ---------- Confeti (canvas ligero, ~1.6 s) ----------
  function confetti(amount = 120) {
    if (reduceMotion()) return;
    const c = document.createElement("canvas");
    c.className = "axo-confetti";
    c.setAttribute("aria-hidden", "true");
    const dpr = Math.min(devicePixelRatio || 1, 2);
    c.width = innerWidth * dpr;
    c.height = innerHeight * dpr;
    document.body.append(c);
    const ctx = c.getContext("2d");
    ctx.scale(dpr, dpr);
    const colors = ["#a78bfa", "#22d3ee", "#fbbf24", "#f06f9f", "#4ade80", "#f8fafc"];
    const parts = Array.from({ length: amount }, () => ({
      x: innerWidth * (0.2 + Math.random() * 0.6),
      y: innerHeight * 0.35,
      vx: (Math.random() - 0.5) * 12,
      vy: -6 - Math.random() * 9,
      r: 4 + Math.random() * 5,
      a: Math.random() * Math.PI,
      va: (Math.random() - 0.5) * 0.3,
      color: colors[(Math.random() * colors.length) | 0],
    }));
    const start = performance.now();
    (function frame(t) {
      const k = (t - start) / 1600;
      ctx.clearRect(0, 0, innerWidth, innerHeight);
      ctx.globalAlpha = Math.max(0, 1 - Math.max(0, k - 0.6) / 0.4);
      for (const p of parts) {
        p.vy += 0.35;
        p.x += p.vx;
        p.y += p.vy;
        p.vx *= 0.99;
        p.a += p.va;
        ctx.save();
        ctx.translate(p.x, p.y);
        ctx.rotate(p.a);
        ctx.fillStyle = p.color;
        ctx.fillRect(-p.r / 2, -p.r / 2, p.r, p.r * 0.6);
        ctx.restore();
      }
      if (k < 1) requestAnimationFrame(frame);
      else c.remove();
    })(start);
  }

  // ---------- 1. Reacción en la respuesta ----------
  let lastAnswer = null;
  let lastAnswerId = "";
  let lastAnswerAt = 0;
  const ANSWER = ".route-option, .hunt-word, main .route-choices button, main [role=group] button";

  function answerTarget(el) {
    const opt = el.closest(ANSWER);
    if (opt) return opt;
    // Botones tipo "Comprobar": la respuesta vive en el campo de texto del mismo panel.
    const btn = el.closest("main button");
    if (!btn) return null;
    const panel = btn.closest("form, article, section, .card");
    return panel?.querySelector("input:not([type=hidden]), textarea") || null;
  }

  document.addEventListener(
    "click",
    (e) => {
      const t = answerTarget(e.target);
      if (!t) return;
      // Nuevo intento: limpiar marcas de error anteriores.
      document.querySelectorAll('[data-axo-fb="wrong"]').forEach((x) => x.removeAttribute("data-axo-fb"));
      lastAnswer = t;
      lastAnswerId = t.id || "";
      lastAnswerAt = performance.now();
    },
    true
  );

  let lastReaction = 0;
  document.addEventListener("axo:reaction", (e) => {
    const now = performance.now();
    if (now - lastReaction < 300) return; // varias mascotas en pantalla emiten lo mismo
    lastReaction = now;
    if (!lastAnswer || now - lastAnswerAt > 2000) return;
    // React a veces reemplaza el elemento (por ejemplo, el campo de respuesta tras un error).
    const el = lastAnswer.isConnected ? lastAnswer : lastAnswerId && document.getElementById(lastAnswerId);
    if (!el) return;
    const right = e.detail.state === "celebrate";
    el.removeAttribute("data-axo-fb");
    void el.offsetWidth; // reinicia la animación
    el.setAttribute("data-axo-fb", right ? "right" : "wrong");
    if (!right) {
      setTimeout(() => {
        if (el.getAttribute("data-axo-fb") === "wrong") el.setAttribute("data-axo-fb", "wrong-rest");
      }, 1800);
    }
    lastAnswer = null;
  });
  addEventListener("hashchange", () => document.querySelectorAll("[data-axo-fb]").forEach((x) => x.removeAttribute("data-axo-fb")));

  // ---------- 2. XP y nivel ----------
  const levelOf = (xp) => {
    let l = Math.floor((1 + Math.sqrt(1 + (xp / 100) * 8)) / 2);
    const need = (n) => 50 * (n - 1) * n;
    if (need(l) > xp) l--;
    if (need(l + 1) <= xp) l++;
    return l;
  };
  let lastXp = null;

  function xpBadge(wallet, delta) {
    const r = wallet.getBoundingClientRect();
    const b = document.createElement("div");
    b.className = "axo-xp-badge";
    b.setAttribute("aria-hidden", "true");
    b.textContent = `+${delta} XP`;
    b.style.left = `${r.left + r.width / 2}px`;
    b.style.top = `${r.bottom + 6}px`;
    document.body.append(b);
    setTimeout(() => b.remove(), 1800);
    wallet.removeAttribute("data-axo-pulse");
    void wallet.offsetWidth;
    wallet.setAttribute("data-axo-pulse", "");
  }

  const live = document.createElement("div");
  live.className = "axo-sr";
  live.setAttribute("role", "status");

  function levelUp(level) {
    confetti(180);
    // Un solo mensaje a la vez: el aviso de nivel reemplaza al globo de la mascota.
    const bubble = document.querySelector(".coach-bubble");
    if (bubble) bubble.hidden = true;
    const m = currentMascot();
    const box = document.createElement("div");
    box.className = "axo-levelup";
    box.innerHTML = `
      <img src="${m === "axolotl" ? `${ASSETS}axolotl/poses/estrella.svg` : `${ASSETS}${m}/celebrate.svg`}" alt="">
      <div><p class="axo-levelup-kicker">¡Subiste de nivel!</p><p class="axo-levelup-title">Nivel ${level}</p>
      <p class="axo-levelup-text">${MASCOT_NAMES[m]} está orgulloso de tu esfuerzo.</p></div>`;
    const ok = document.createElement("button");
    ok.type = "button";
    ok.textContent = "¡Genial!";
    ok.addEventListener("click", () => box.remove());
    box.append(ok);
    document.body.append(box);
    live.textContent = `Subiste al nivel ${level}.`;
    setTimeout(() => box.remove(), 5000);
  }

  function checkXp() {
    const wallet = document.querySelector(".header-wallet");
    if (!wallet) return;
    const xp = parseInt(wallet.textContent, 10);
    if (Number.isNaN(xp)) return;
    if (lastXp !== null && xp > lastXp) {
      xpBadge(wallet, xp - lastXp);
      live.textContent = `Ganaste ${xp - lastXp} XP.`;
      if (levelOf(xp) > levelOf(lastXp)) levelUp(levelOf(xp));
      else if (xp - lastXp >= 10) confetti(70);
    }
    lastXp = xp;
  }

  // ---------- 3. Resultados del diagnóstico ----------
  function enhanceResults() {
    const results = document.querySelector(".route-results");
    if (!results || results.dataset.axoEnhanced) return;
    results.dataset.axoEnhanced = "1";

    let strong = 0;
    let reinforce = 0;
    const firstGaps = [];
    results.querySelectorAll(".route-panel").forEach((panel) => {
      let gap = null;
      panel.querySelectorAll(".route-breakdown li").forEach((li) => {
        const [nameEl, valEl] = li.querySelectorAll("span");
        const m = (valEl?.textContent || "").match(/(\d+)\s*\/\s*(\d+)/);
        if (!m) return;
        const ok = valEl.textContent.includes("Fortaleza");
        ok ? strong++ : reinforce++;
        if (!ok && !gap) gap = nameEl.textContent;
        li.dataset.axoStatus = ok ? "strong" : "reinforce";
        const bar = document.createElement("div");
        bar.className = "axo-skill-bar";
        bar.setAttribute("aria-hidden", "true");
        const fill = document.createElement("i");
        fill.style.setProperty("--w", `${(100 * Number(m[1])) / Math.max(1, Number(m[2]))}%`);
        bar.append(fill);
        li.append(bar);
      });
      const area = panel.querySelector("h3")?.textContent.split("·")[0].trim();
      if (gap) firstGaps.push(`${area}: <strong>${gap}</strong>`);
    });

    let unsure = 0;
    try {
      unsure = (JSON.parse(localStorage.getItem("axo.learning.v1") || "{}").answers || []).filter((a) => a === -1).length;
    } catch {
      /* sin almacenamiento */
    }
    const m = currentMascot();
    const card = document.createElement("section");
    card.className = "axo-results-summary";
    card.innerHTML = `
      <img src="${m === "axolotl" ? `${ASSETS}axolotl/poses/graduado.svg` : `${ASSETS}${m}/celebrate.svg`}" alt="${MASCOT_NAMES[m]} celebrando">
      <div>
        <p class="axo-results-kicker">¡Terminaste tu diagnóstico!</p>
        <div class="axo-results-chips">
          <span class="axo-chip strong">${strong} ${strong === 1 ? "fortaleza" : "fortalezas"}</span>
          <span class="axo-chip reinforce">${reinforce} por reforzar</span>
          ${unsure ? `<span class="axo-chip unsure">${unsure} × “todavía no lo sé”</span>` : ""}
        </div>
        ${firstGaps.length ? `<p>Para empezar a reforzar: ${firstGaps.join(" · ")}</p>` : `<p>¡Empiezas con todo a favor! Tu ruta te propondrá retos.</p>`}
        ${unsure ? `<p class="axo-results-note">Gracias por decir cuando no sabías: así tu ruta empieza donde de verdad estás.</p>` : ""}
      </div>`;
    results.before(card);
    confetti(150);
  }

  // ---------- Arranque ----------
  function tick() {
    checkXp();
    enhanceResults();
  }
  function start() {
    document.body.append(live);
    tick();
    let queued = false;
    new MutationObserver(() => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => {
        queued = false;
        tick();
      });
    }).observe(document.getElementById("app") || document.body, { childList: true, subtree: true, characterData: true });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
