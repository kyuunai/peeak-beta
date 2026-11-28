// ---------- the cooking pot (user, 2026-11-21: "a little pop-up inside of peeak. ... in the bottom right like a pot in a stove,
// with an animation per percentage of when a job is about to be done ... 0-50% a light boil, then 50-75% the lid is rattling,
// then 75-100% boiling over and the lid is jumping around, then it settles when a job is done, paired with the notification
// ping"). Tried first on its own page (lab\pot.html): the user picked the badge ring with the line pot, and for several jobs
// "one card" or "a card per job" (Customization). It follows /api/cooking (peeak_cooking.py): fix rounds, the export and the
// warning fixes, requests Claude took. The sound stays the notifications' own ping (a sample plays the chime). ----------
const CK = (() => {
  const NS = "http://www.w3.org/2000/svg", CALM = matchMedia("(prefers-reduced-motion: reduce)");
  const rnd = (a, b) => a + Math.random() * (b - a), clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const el = (tag, attrs, parent) => { const e = document.createElementNS(NS, tag); for (const k in attrs || {}) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; };
  let uid = 0, clock = 0;
  function levels(p) {   // each stage: heat, bubbles a second, lid rattles and jumps a second, steam a second, foam
    if (p < .5) { const k = p / .5; return { stage: 0, heat: .25 + .27 * k, bub: .5 + 1.2 * k, rattle: 0, jump: 0, steam: .55 + .7 * k, foam: 0 }; }
    if (p < .75) { const k = (p - .5) / .25; return { stage: 1, heat: .56 + .2 * k, bub: 2 + 2 * k, rattle: 4.5 + 7 * k, jump: 0, steam: 1.5 + 1 * k, foam: 0 }; }
    const k = clamp((p - .75) / .25); return { stage: 2, heat: .8 + .2 * k, bub: 2, rattle: 6, jump: 1 + 1.3 * k, steam: 2.6 + 1 * k, foam: .45 + .55 * k };
  }
  function spawnN(rate, dt, f) { let n = rate * dt; while (n > 0) { if (Math.random() < Math.min(1, n)) f(); n -= 1; } }
  const BLOBS = Array.from({ length: 11 }, (_, i) => ({ x: 53 + i * 9.4, r: 4.6 + (i * 37 % 7) / 3.5, ph: i * 1.3 }));
  const GEO = { pivot: [100, 99], edgeL: [55, 97], edgeR: [145, 97], sideL: [50, 94], sideR: [150, 94], knob: [100, 70], steamDx: [-14, 0, 14],
    rimY: 99, rimX0: 53, rimX1: 147, flameY: 172, flameXs: [76, 88, 100, 112, 124], dripY: 104, blobs: BLOBS,
    drips: [{ x: 63, m: 18 }, { x: 81, m: 28 }, { x: 104, m: 14 }, { x: 122, m: 31 }, { x: 138, m: 20 }],
    shake: ["M44,86 L37,81", "M42,94 L34,94", "M156,86 L163,81", "M158,94 L166,94"] };
  const SQUIG = "M0,0 c-3.5,-4.5 3.5,-8.5 0,-13 c-3.5,-4.5 3.5,-8.5 0,-13";
  class Pot {   // one pot: its own lid and bits, following its job ({target, done, doneAt, failed})
    constructor(svg, job) {
      this.g = GEO; this.job = job;
      this.S = { p: job.target, off: job.done ? 1 : 0, heat: 0, foam: 0, shake: 0, stage: 0, lid: { x: 0, vx: 0, y: 0, vy: 0, a: 0, va: 0 }, bubbles: [], steam: [], drops: [] };
      while (svg.firstChild) svg.removeChild(svg.firstChild);
      svg.setAttribute("viewBox", "0 0 200 200");
      this.draw = (UI.potArt === "gauge" ? buildGauge : UI.potArt === "anvil" ? buildAnvil : build)(svg, this);
    }
    lidPoint(px, py) {
      const L = this.S.lid, [cx, cy] = this.g.pivot, a = L.a * Math.PI / 180, dx = px - cx, dy = py - cy;
      return [cx + dx * Math.cos(a) - dy * Math.sin(a) + L.x, cy + dx * Math.sin(a) + dy * Math.cos(a) + L.y];
    }
    curl(x, y, side, s) { const S = this.S; if (S.steam.length > 11) return;
      S.steam.push({ x, y, vx: side * rnd(6, 12), vy: -rnd(10, 16) * (side ? 1.2 : 1), rot: side * rnd(18, 32), s: rnd(.75, 1.05) * s, life: rnd(1.5, 2.1), age: 0, ph: rnd(0, 6) }); }
    update(dt) {
      const S = this.S, g = this.g, L = S.lid, J = this.job, calm = CALM.matches;
      S.p += (J.target - S.p) * Math.min(1, dt * 3.2);
      const lv = levels(S.p);
      S.off = J.done ? Math.min(1, S.off + dt / 1.1) : Math.max(0, S.off - dt * 3);
      const on = 1 - S.off, heat = lv.heat * on, cm = calm ? .35 : 1;
      S.heat = heat; S.stage = J.done ? 3 : lv.stage;
      S.foam += ((J.done ? 0 : lv.foam) - S.foam) * Math.min(1, dt * (J.done ? 1.5 : 1.1));
      S.shake = Math.max(0, S.shake - dt * 3.2);
      if (!J.done) {   // rattles from 50% (a small hop, only while the lid rests), jumps from 75% (from the rim, never on top of another)
        if (Math.random() < lv.rattle * dt && L.y > -.6) { L.vy = Math.max(-55, L.vy - rnd(28, 46) * cm); L.va += rnd(-80, 80) * cm; L.vx += rnd(-12, 12) * cm; S.shake = Math.max(S.shake, .75); }
        if (!calm && L.y > -1.5 && Math.random() < lv.jump * dt) {
          L.vy = Math.max(-135, L.vy - rnd(75, 125)); L.va += rnd(-220, 220); L.vx += rnd(-26, 26); S.shake = 1;
          this.curl(...this.lidPoint(...g.sideL), -1, 1); this.curl(...this.lidPoint(...g.sideR), 1, 1);
          for (let i = 0; i < 4; i++) S.drops.push({ x: rnd(g.rimX0 + 8, g.rimX1 - 8), y: g.rimY - 2, vx: rnd(-26, 26), vy: -rnd(55, 95), r: rnd(1.4, 2.2) });
        }
      }
      L.vy += 900 * dt; L.y += L.vy * dt;
      if (L.y > 0) { L.y = 0; L.vy = Math.abs(L.vy) > 25 ? -L.vy * .28 : 0; }
      L.va += (-190 * L.a - (L.y < 0 ? 6 : 14) * L.va) * dt; L.a = clamp(L.a + L.va * dt, -15, 15);
      L.vx += (-120 * L.x - 12 * L.vx) * dt; L.x = clamp(L.x + L.vx * dt, -5, 5);
      spawnN(lv.bub * on, dt, () => { if (S.bubbles.length > 14) return; const side = Math.random() < .5 ? -1 : 1, b = side < 0 ? g.edgeL : g.edgeR, [x, y] = this.lidPoint(b[0] + rnd(-3, 3), b[1]);
        S.bubbles.push({ x, y, vx: side * rnd(3, 8), vy: -rnd(12, 20), r: rnd(1.6, 2.6) + lv.stage * .35, life: rnd(.55, .9), age: 0 }); });
      S.bubbles = S.bubbles.filter(b => { b.age += dt; b.x += b.vx * dt; b.y += b.vy * dt; return b.age < b.life; });
      spawnN(lv.steam * on, dt, () => { const [x, y] = this.lidPoint(g.knob[0] + g.steamDx[Math.floor(Math.random() * 3)] + rnd(-3, 3), g.knob[1]); this.curl(x, y, 0, .85 + .25 * heat); });
      if (-L.y > 2) spawnN(2.2 * on, dt, () => { const side = Math.random() < .5 ? -1 : 1; this.curl(...this.lidPoint(...(side < 0 ? g.sideL : g.sideR)), side, .9); });
      if (J.done && clock - J.doneAt < 1.6) spawnN(.9, dt, () => this.curl(...this.lidPoint(g.knob[0], g.knob[1]), 0, .8));   // a last wisp
      S.steam = S.steam.filter(s => { s.age += dt; s.x += s.vx * dt + Math.sin(clock * 2.4 + s.ph) * 3 * dt; s.y += s.vy * dt; return s.age < s.life; });
      S.drops = S.drops.filter(d => { d.vy += 420 * dt; d.x += d.vx * dt; d.y += d.vy * dt; return d.y < g.rimY + 22; }).slice(-24);
    }
  }
  const mkPool = (g, tag, attrs) => { const a = []; return { get(i) { if (!a[i]) a[i] = el(tag, attrs, g); a[i].style.display = ""; return a[i]; },
    trim(n) { for (let i = n; i < a.length; i++) a[i].style.display = "none"; } }; };
  function build(svg, pot) {   // the badge ring and disc, with the line pot inside (the pot and its steam centred in the disc)
    const S = pot.S, geo = pot.g, cid = "ckclip" + (++uid), C = 2 * Math.PI * 92;
    el("circle", { cx: 100, cy: 100, r: 92, class: "ck-ring-track" }, svg);
    const ring = el("circle", { cx: 100, cy: 100, r: 92, class: "ck-ring", transform: "rotate(-90 100 100)", "stroke-dasharray": C.toFixed(2), "stroke-dashoffset": C.toFixed(2) }, svg);
    el("circle", { cx: 100, cy: 100, r: 82, class: "ck-disc" }, svg);
    const cp = el("clipPath", { id: cid }, el("defs", {}, svg)); el("circle", { cx: 100, cy: 100, r: 81 }, cp);
    const g = el("g", { transform: "translate(22 12.6) scale(.78)" }, el("g", { "clip-path": `url(#${cid})` }, svg));
    el("path", { d: "M44,175 H156", class: "ck-ln" }, g);
    const fl = geo.flameXs.map((x, i) => { const t = el("g", {}, g); el("path", { d: "M0,0 C-7,-1 -7,-11 0,-20 C7,-11 7,-1 0,0Z", class: "ck-flame" }, t); return { g: t, x, outer: i === 0 || i === 4, seed: i * 2.1 }; });
    el("path", { d: "M55,112.5 h-8 a4,4 0 0 0 0,8 h8", class: "ck-ln" }, g);
    el("path", { d: "M145,112.5 h8 a4,4 0 0 1 0,8 h-8", class: "ck-ln" }, g);
    el("path", { d: "M55,106 H145 L141,151 Q140,158 133,158 H67 Q60,158 59,151 Z", class: "ck-lnf" }, g);
    el("path", { d: "M60,124 H140", class: "ck-lna" }, g);
    el("rect", { x: 55, y: 94.5, width: 90, height: 6, rx: 2, class: "ck-water" }, g);
    el("rect", { x: 51, y: 99, width: 98, height: 8, rx: 4, class: "ck-lnf" }, g);
    const bub = mkPool(el("g", {}, g), "circle", { class: "ck-bub" });
    const lid = el("g", {}, g);
    el("path", { d: "M57,98 Q100,65 143,98 Z", class: "ck-lnf" }, lid);
    el("rect", { x: 53, y: 95.5, width: 94, height: 5, rx: 2.5, class: "ck-lnf" }, lid);
    el("rect", { x: 94, y: 74, width: 12, height: 8, rx: 4, class: "ck-lnf" }, lid);
    const spill = el("g", {}, g);
    const drips = geo.drips.map(d => ({ line: el("line", { class: "ck-drip", x1: d.x, x2: d.x, y1: geo.dripY, y2: geo.dripY }, spill), end: el("circle", { class: "ck-foam", cx: d.x, cy: geo.dripY, r: 0 }, spill), d, ph: d.x * .13 }));
    const blobs = geo.blobs.map(b => el("circle", { class: "ck-foam", cx: b.x, cy: geo.rimY, r: 0 }, spill));
    const shake = el("g", { class: "ck-shake", opacity: 0 }, g); geo.shake.forEach(d => el("path", { d }, shake));
    const steam = mkPool(el("g", { class: "ck-steam" }, g), "path", { d: SQUIG }), drops = mkPool(el("g", {}, g), "circle", { class: "ck-drop" });
    return () => {
      const t = clock, heat = S.heat, L = S.lid, f = S.foam, over = clamp((f - .45) / .55);
      for (const x of fl) {
        const flick = .86 + .14 * Math.sin(t * 11 + x.seed) * Math.sin(t * 6.3 + x.seed * 1.7);
        const h = (x.outer ? clamp((heat - .55) / .3) * .8 : 1) * (heat < .02 ? 0 : (.28 + .62 * heat) * flick);
        x.g.setAttribute("transform", `translate(${(100 + (x.x - 100) * (.9 + .25 * heat)).toFixed(2)} ${geo.flameY}) scale(${(.7 + .4 * heat).toFixed(3)} ${h.toFixed(3)})`);
        x.g.style.display = h < .02 ? "none" : "";
      }
      S.bubbles.forEach((b, i) => { const k = b.age / b.life, e = bub.get(i); e.setAttribute("cx", b.x.toFixed(2)); e.setAttribute("cy", b.y.toFixed(2));
        e.setAttribute("r", (b.r * (k < .8 ? .5 + .5 * k / .8 : 1 + (k - .8) * 2)).toFixed(2)); e.setAttribute("opacity", (k < .8 ? 1 : 1 - (k - .8) / .2).toFixed(2)); });
      bub.trim(S.bubbles.length);
      lid.setAttribute("transform", `translate(${L.x.toFixed(2)} ${L.y.toFixed(2)}) rotate(${L.a.toFixed(2)} 100 99)`);
      geo.blobs.forEach((b, i) => blobs[i].setAttribute("r", (f < .03 ? 0 : b.r * clamp(f / .5) * (1 + .1 * Math.sin(t * 5 + b.ph))).toFixed(2)));
      drips.forEach(({ line, end, d, ph }) => { const len = over * d.m * (1 + .08 * Math.sin(t * 2.4 + ph));
        line.setAttribute("y2", (geo.dripY + len).toFixed(2)); line.style.display = over > 0 ? "" : "none";
        end.setAttribute("cy", (geo.dripY + len + 1.5).toFixed(2)); end.setAttribute("r", (over > 0 ? 3 + .6 * over : 0).toFixed(2)); });
      shake.setAttribute("opacity", S.shake.toFixed(2)); shake.setAttribute("transform", `translate(0 ${(L.y * .6).toFixed(2)})`);
      S.steam.forEach((s, i) => { const k = s.age / s.life, e = steam.get(i);
        e.setAttribute("transform", `translate(${s.x.toFixed(2)} ${s.y.toFixed(2)}) rotate(${s.rot.toFixed(1)}) scale(${(s.s * (.85 + .3 * k)).toFixed(3)})`);
        e.setAttribute("opacity", (Math.sin(Math.PI * k) * .9).toFixed(3)); });
      steam.trim(S.steam.length);
      S.drops.forEach((d, i) => { const e = drops.get(i); e.setAttribute("cx", d.x.toFixed(2)); e.setAttribute("cy", d.y.toFixed(2)); e.setAttribute("r", d.r.toFixed(2)); });
      drops.trim(S.drops.length);
      if (pot.job.unknown && !pot.job.done) {   // no share to show: a short arc going round, never a fraction
        ring.setAttribute("stroke-dasharray", `${(C * .16).toFixed(1)} ${C.toFixed(1)}`); ring.setAttribute("stroke-dashoffset", "0");
        ring.setAttribute("transform", `rotate(${((clock * 140) % 360 - 90).toFixed(1)} 100 100)`); ring.style.stroke = "var(--accent)";
        return;
      }
      ring.setAttribute("stroke-dasharray", C.toFixed(2)); ring.setAttribute("transform", "rotate(-90 100 100)");
      ring.setAttribute("stroke-dashoffset", (C * (1 - (S.stage === 3 ? 1 : S.p))).toFixed(2));
      ring.style.stroke = pot.job.failed ? "var(--danger)" : ["var(--accent)", "var(--open)", "var(--brand)", "var(--done)"][S.stage];
    };
  }
  // ----- two more styles on the same engine (user, 2026-11-23: "an rpm gauge or a hammer and anvil ... the same artstyle as
  // the pot"): the same ring, disc and stages (0-50 %, 50-75 %, 75-100 %, done) and the same flat lines in the palette -----
  function base(svg, pot) {   // the badge ring and disc; returns the drawing group (the pot's scale) and the ring painter
    const S = pot.S, cid = "ckclip" + (++uid), C = 2 * Math.PI * 92;
    el("circle", { cx: 100, cy: 100, r: 92, class: "ck-ring-track" }, svg);
    const ring = el("circle", { cx: 100, cy: 100, r: 92, class: "ck-ring", transform: "rotate(-90 100 100)", "stroke-dasharray": C.toFixed(2), "stroke-dashoffset": C.toFixed(2) }, svg);
    el("circle", { cx: 100, cy: 100, r: 82, class: "ck-disc" }, svg);
    const cp = el("clipPath", { id: cid }, el("defs", {}, svg)); el("circle", { cx: 100, cy: 100, r: 81 }, cp);
    const g = el("g", { transform: "translate(22 12.6) scale(.78)" }, el("g", { "clip-path": `url(#${cid})` }, svg));
    const paintRing = () => {
      if (pot.job.unknown && !pot.job.done) {
        ring.setAttribute("stroke-dasharray", `${(C * .16).toFixed(1)} ${C.toFixed(1)}`); ring.setAttribute("stroke-dashoffset", "0");
        ring.setAttribute("transform", `rotate(${((clock * 140) % 360 - 90).toFixed(1)} 100 100)`); ring.style.stroke = "var(--accent)"; return;
      }
      ring.setAttribute("stroke-dasharray", C.toFixed(2)); ring.setAttribute("transform", "rotate(-90 100 100)");
      ring.setAttribute("stroke-dashoffset", (C * (1 - (S.stage === 3 ? 1 : S.p))).toFixed(2));
      ring.style.stroke = pot.job.failed ? "var(--danger)" : ["var(--accent)", "var(--open)", "var(--brand)", "var(--done)"][S.stage];
    };
    return { g, paintRing };
  }
  function buildGauge(svg, pot) {   // an RPM gauge: the needle climbs with the share, shivers past 50 %, bounces in the red past 75 %
    const S = pot.S, { g, paintRing } = base(svg, pot), cx = 100, cy = 122, R0 = 60;
    const pt = (p, r) => { const a = (210 - 240 * p) * Math.PI / 180; return [cx + r * Math.cos(a), cy - r * Math.sin(a)]; };
    const arc = (p0, p1, r) => { const [x0, y0] = pt(p0, r), [x1, y1] = pt(p1, r); return `M${x0.toFixed(1)},${y0.toFixed(1)} A${r},${r} 0 ${(p1 - p0) * 240 > 180 ? 1 : 0} 1 ${x1.toFixed(1)},${y1.toFixed(1)}`; };
    el("path", { d: "M52,175 H148", class: "ck-ln" }, g);
    el("path", { d: arc(0, .78, R0), class: "ck-ln" }, g);
    const red = el("path", { d: arc(.8, 1, R0), class: "ck-lna" }, g);
    for (let i = 0; i <= 8; i++) { const [x0, y0] = pt(i / 8, R0 - 8), [x1, y1] = pt(i / 8, R0 - (i % 2 ? 13 : 17)); el("path", { d: `M${x0.toFixed(1)},${y0.toFixed(1)} L${x1.toFixed(1)},${y1.toFixed(1)}`, class: "ck-ln" }, g); }
    const lbl = el("text", { x: cx, y: cy + 30, "text-anchor": "middle", "font-size": 13, "font-weight": 700, fill: "var(--muted)", "letter-spacing": "2" }, g); lbl.textContent = "RPM";
    const needle = el("path", { d: `M${cx},${cy + 9} L${cx},${cy - 50}`, class: "ck-ln" }, g);
    el("circle", { cx, cy, r: 8, class: "ck-lnf" }, g);
    const puffs = [], puffG = el("g", { class: "ck-steam" }, g), pool = mkPool(puffG, "path", { d: SQUIG });
    let shown = 0;
    return () => {
      const t = clock, done = S.stage === 3;
      const want = done ? .06 : S.p;
      shown += (want - shown) * Math.min(1, .12 + (done ? .02 : 0));
      const jitter = done ? 0 : (S.stage >= 1 ? Math.sin(t * 38) * .008 * S.stage : 0) + S.shake * .035 * Math.sin(t * 61) + (S.stage === 2 ? Math.max(0, Math.sin(t * 9)) * .025 : 0);
      const p = clamp(shown + jitter, 0, 1.02), ang = 210 - 240 * p;
      needle.setAttribute("transform", `rotate(${(90 - ang).toFixed(2)} ${cx} ${cy})`);
      needle.style.stroke = p > .8 && !done ? "var(--brand)" : "";
      red.setAttribute("opacity", (S.stage === 2 && !done ? .55 + .45 * Math.abs(Math.sin(t * 6)) : 1).toFixed(2));
      if (!done && S.stage >= 1 && Math.random() < (S.stage === 2 ? .09 : .035) && puffs.length < 8) puffs.push({ x: 150 + rnd(-3, 3), y: 168, vx: rnd(6, 14), vy: -rnd(14, 22), age: 0, life: rnd(1, 1.5) });
      for (const q of puffs) { q.age += 1 / 60; q.x += q.vx / 60; q.y += q.vy / 60; }
      for (let i = puffs.length - 1; i >= 0; i--) if (puffs[i].age > puffs[i].life) puffs.splice(i, 1);
      puffs.forEach((q, i) => { const k = q.age / q.life, e = pool.get(i); e.setAttribute("transform", `translate(${q.x.toFixed(1)} ${q.y.toFixed(1)}) rotate(40) scale(${(.55 + .35 * k).toFixed(2)})`); e.setAttribute("opacity", (Math.sin(Math.PI * k) * .85).toFixed(2)); });
      pool.trim(puffs.length);
      paintRing();
    };
  }
  function buildAnvil(svg, pot) {   // a hammer and anvil: the bar glows hotter, the strikes come faster, sparks fly past 75 %
    const S = pot.S, { g, paintRing } = base(svg, pot), PV = [176, 104];
    el("path", { d: "M44,175 H156", class: "ck-ln" }, g);
    el("path", { d: "M36,121 Q58,117 70,117 H152 V131 H132 Q121,133 119,141 V150 H134 Q140,150 140,156 V165 H64 V156 Q64,150 70,150 H86 V141 Q84,133 74,131 Q56,129 36,121 Z", class: "ck-lnf" }, g);
    const bar = el("rect", { x: 92, y: 110.5, width: 44, height: 7, rx: 3, class: "ck-lnf" }, g);
    const sparkG = el("g", {}, g), pool = mkPool(sparkG, "line", { class: "ck-flame", "stroke-linecap": "round" });
    const ham = el("g", {}, g);
    el("path", { d: `M${PV[0]},${PV[1]} L124,104`, class: "ck-ln" }, ham);
    el("rect", { x: 108, y: 88, width: 18, height: 22, rx: 3, class: "ck-lnf" }, ham);
    el("circle", { cx: PV[0], cy: PV[1], r: 4.5, class: "ck-lnf" }, ham);
    const sparks = []; let ph = .3, lift = 40;
    return () => {
      const done = S.stage === 3, heat = S.heat, dt = 1 / 60;
      const rate = done ? 0 : .55 + 2.1 * S.p + (S.stage === 2 ? .6 : 0);
      if (!done) {
        const was = ph; ph = (ph + rate * dt) % 1;
        if (ph < was) {   // the strike
          const n = S.stage === 2 ? 9 : S.stage === 1 ? 5 : 2;
          for (let i = 0; i < n && sparks.length < 26; i++) sparks.push({ x: 114 + rnd(-6, 8), y: 110, vx: rnd(-70, 70), vy: -rnd(40, 110), age: 0, life: rnd(.35, .7) });
        }
        const k = ph < .78 ? ph / .78 : 1 - (ph - .78) / .22;   // a slow lift, a fast swing down
        lift = 4 + 48 * Math.pow(k, .8);
      } else lift += (24 - lift) * .08;
      ham.setAttribute("transform", `rotate(${lift.toFixed(2)} ${PV[0]} ${PV[1]})`);
      bar.style.fill = done ? "color-mix(in srgb,var(--done) 45%,var(--panel2))" : `color-mix(in srgb,var(--brand) ${Math.round(25 + 70 * heat)}%,var(--open))`;
      for (const s of sparks) { s.age += dt; s.vy += 260 * dt; s.x += s.vx * dt; s.y += s.vy * dt; }
      for (let i = sparks.length - 1; i >= 0; i--) if (sparks[i].age > sparks[i].life) sparks.splice(i, 1);
      sparks.forEach((s, i) => { const e = pool.get(i), k = s.age / s.life; e.setAttribute("x1", s.x.toFixed(1)); e.setAttribute("y1", s.y.toFixed(1));
        e.setAttribute("x2", (s.x - s.vx * .04).toFixed(1)); e.setAttribute("y2", (s.y - s.vy * .04).toFixed(1)); e.setAttribute("opacity", (1 - k).toFixed(2)); });
      pool.trim(sparks.length);
      paintRing();
    };
  }
  // ----- the jobs: one record each, from /api/cooking (or the samples) -----
  const R = new Map(), GONE = new Map(), ST = { key: "", hidden: null, sel: null, raf: 0, last: 0, poll: 0 };
  const STAGES = { pot: ["Light boil", "Rolling boil", "Boiling over", "Done"], gauge: ["Revving up", "High revs", "Redline", "Done"],
    anvil: ["Heating up", "Hammering", "Sparks flying", "Done"] };
  const STAGE = new Proxy([], { get: (_, i) => (STAGES[UI.potArt] || STAGES.pot)[i] }), BAR = ["var(--accent)", "var(--open)", "var(--brand)", "var(--done)"];
  const on = () => UI.pot !== false;
  function targetOf(r) {   // the user, 2026-11-21: "make sure to be accurate with the percentages ... that is a must"
    if (r.job.done) return 1;
    if (r.sim) return r.sim(Date.now());
    r.job.unknown = r.item.progress == null;
    if (!r.job.unknown) return r.item.progress;   // the share of steps finished, exactly: no creeping, no clock
    return .18;   // no steps to go by: the pot simmers, the ring spins, and no number is shown
  }
  function finish(r, failed) { if (r.job.done) return; r.job.done = true; r.job.failed = !!failed; r.job.doneAt = clock; r.doneAt = Date.now(); }
  function merge(items) {
    const now = Date.now(), seen = new Set();
    for (const it of items) {
      if (GONE.has(it.id)) continue;   // it finished and left; the server lists it a little longer
      seen.add(it.id);
      let r = R.get(it.id);
      if (!r) { r = { id: it.id, item: it, job: { target: 0, done: false, doneAt: 0, failed: false }, first: now, stepAt: now }; R.set(it.id, r); }
      if (it.step !== r.item.step) r.stepAt = now;
      r.item = it;
      if (it.done) finish(r, it.failed);
    }
    for (const r of R.values()) if (!r.sim && !seen.has(r.id)) finish(r, false);   // gone from the list without "done": it's over
  }
  const live = () => [...R.values()].sort((a, b) => a.first - b.first);
  function root() { let e = document.getElementById("ckroot"); if (!e) { e = document.createElement("div"); e.id = "ckroot"; e.setAttribute("role", "status"); e.setAttribute("aria-live", "polite"); document.body.appendChild(e); pill(); } return e; }
  // in the player the pot sat on the notes list (user, 2026-11-26: "Shrink to a pill"): there it's a small pill with the
  // job and its share, and a click opens the full card above it (again closes it); the start screen keeps the full card
  function pill() {
    const b = document.createElement("button"); b.id = "ckpill"; b.className = "btn"; b.setAttribute("aria-expanded", "false");
    b.innerHTML = `<i aria-hidden="true"></i><span></span><em aria-hidden="true">▴</em>`;
    b.onclick = () => { const o = document.body.classList.toggle("ckopen"); b.setAttribute("aria-expanded", String(o)); put(b.querySelector("em"), o ? "▾" : "▴"); };
    document.body.appendChild(b);
  }
  function paintPill() {
    const b = document.getElementById("ckpill"); if (!b) return;
    const all = live(), busy = all.filter(r => !r.job.done);
    const r = R.get(ST.sel) || busy.sort((x, y) => y.job.target - x.job.target)[0] || all[0];
    if (!r) return;
    const done = r.job.done, unk = !done && (r.job.unknown ?? r.item.progress == null), stage = r.pot ? r.pot.S.stage : 0;
    const pct = done ? (r.job.failed ? "✗" : "✓") : unk ? "…" : Math.round(r.job.target * 100) + "%";
    put(b.querySelector("span"), `${r.item.code || "Job"} · ${pct}${all.length > 1 ? ` · +${all.length - 1}` : ""}`);
    put(b, `${busy.length || "No"} job${busy.length === 1 ? "" : "s"} cooking: click for the details`, "title");
    putStyle(b.querySelector("i"), "background", r.job.failed ? "var(--danger)" : `conic-gradient(${BAR[done ? 3 : stage]} ${done || unk ? 100 : Math.round(r.job.target * 100)}%, var(--line) 0)`);
  }
  function etaText(it) {   // the estimate from the server (user, 2026-11-23: "an estimated time ... when the job is likely to finish")
    if (it.done || it.failed || !it.eta_s) return "";
    if (it.eta_long) return " · taking a bit longer than usual";
    const m = Math.round(it.eta_s / 60), s = m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? " " + (m % 60) + " min" : ""}`;
    const at = new Date(Date.now() + it.eta_s * 1000), hh = at.getHours(), mm = String(at.getMinutes()).padStart(2, "0");
    return ` · about ${s} left, done around ${(hh % 12) || 12}:${mm} ${hh < 12 ? "am" : "pm"} (estimate)`;
  }
  function stepText(r) {
    const it = r.item, t = it.text || "";
    if (it.needs_you && !it.done) return `Needs you: ${it.needs_you}`;   // from the job record (peeak_record.py)
    // a build's exact steps (tools\build_progress.py, 2026-11-23): step = steps finished, text = the step being worked on
    if (it.done_steps && it.of && !it.done) return `${it.step} of ${it.of} ${it.unit || "steps done"} · ${it.stalled || it.hold ? "" : "now: "}${t}` + etaText(it);
    return (it.step && t && !/^Step /.test(t) ? `Step ${it.step} of ${it.of} · ${t}` : t) + etaText(it);
  }
  // the checklist under a build (user, 2026-11-23: "the sub steps is also nice, just show any progress"): ✓ per finished step
  const CL_OPEN = new Set();
  function checklist(box, r) {
    const items = r.item.checklist, sig = items ? r.id + "|" + CL_OPEN.has(r.id) + "|" + items.map(s => s.done ? 1 : 0).join("") : "";
    if (box._sig === sig) return;
    box._sig = sig;
    if (!items || !items.length) { box.innerHTML = ""; return; }
    const open = CL_OPEN.has(r.id), nxt = items.findIndex(s => !s.done);
    box.innerHTML = `<button class="ckclb" title="Every step of this build, ticked as its file lands">${open ? "Hide the steps ▴" : `Show all ${items.length} steps ▾`}</button>`
      + (open ? `<ol class="ckcl">${items.map((s, i) => `<li class="${s.done ? "ok" : i === nxt ? "now" : ""}"><span>${s.done ? "✓" : i === nxt ? "●" : "○"}</span>${esc(s.label)}</li>`).join("")}</ol>` : "");
    box.querySelector(".ckclb").onclick = ev => { ev.stopPropagation(); CL_OPEN.has(r.id) ? CL_OPEN.delete(r.id) : CL_OPEN.add(r.id); checklist(box, r); };
  }
  function notches(bar, r) {   // one notch per step on the bar, so each finished step is a visible move
    const of = r.item.done_steps && r.item.of ? r.item.of : 0;
    if (bar._of === of) return; bar._of = of;
    bar.style.setProperty("--notch", of > 1 && of <= 40 ? `calc(100% / ${of})` : "100%");
    bar.classList.toggle("notched", of > 1 && of <= 40);
  }
  function open(r) { const p = r.item.project; if (p && PROJECTS.some(x => x.name === p)) { showHome(false); if (p !== projName) openProject(p); } }
  function hide() { ST.hidden = new Set(R.keys()); ST.key = ""; layout(); }
  function makeEl(r, mode) {
    const e = document.createElement("div");
    if (mode === "single") {
      e.className = "ckpop"; e.title = r.item.project ? "Open it in the player" : "";
      e.innerHTML = `<button class="ckx" title="Hide until the next job">×</button><svg aria-hidden="true"></svg><div class="ckok"></div><div class="ckjrow"><div class="ckjob"></div><i class="cketa"></i></div><div class="ckstep"></div><div class="ckstate"><span></span><b></b></div><span class="ckbar"><i></i></span><div class="ckclw"></div>`;
      e.querySelector(".ckx").onclick = ev => { ev.stopPropagation(); hide(); };
    } else if (mode === "stove") { e.className = "ckpot"; e.innerHTML = `<i class="cketa"></i><svg aria-hidden="true"></svg><b></b><em></em>`; }
    else { e.className = "ckcard"; e.innerHTML = `<svg aria-hidden="true"></svg><div class="ckt"><div class="ckjrow"><b></b><i class="cketa"></i></div><span></span><span class="ckbar"><i></i></span><div class="ckclw"></div></div><em></em>`; }
    e.onclick = () => { if (mode === "stove" && ST.sel !== r.id) { ST.sel = r.id; return; } open(r); };   // on the stove: the first click picks it, the next opens it
    return e;
  }
  function layout() {   // which way the corner shows them; a pot that keeps showing keeps its own lid and steam
    const box = root(), all = live();
    if (!on() || !all.length || (ST.hidden && all.every(r => ST.hidden.has(r.id)))) { box.innerHTML = ""; ST.key = ""; all.forEach(r => { r.el = r.pot = r.mode = null; }); if (!all.length) ST.hidden = null; return; }
    ST.hidden = null;
    const mode = all.length === 1 ? "single" : UI.potLayout === "cards" ? "cards" : "stove";
    const shown = all.slice(0, mode === "single" ? 1 : 3), rest = all.slice(shown.length);
    const key = mode + "|" + shown.map(r => r.id).join(",") + "|" + rest.length;
    if (key === ST.key) return;
    ST.key = key;
    box.innerHTML = mode === "single" ? "" : mode === "stove"
      ? `<div class="ckstove"><button class="ckx" title="Hide until the next job">×</button><div class="ckh">Cooking<span></span></div><div class="ckrow"></div><div class="ckdet"></div></div>`
      : `<div class="ckstack">${rest.length ? `<div class="ckmorebar">+${rest.length} more cooking: ${esc(rest.map(r => r.item.code).join(", "))}</div>` : ""}</div>`;
    const host = mode === "single" ? box : box.querySelector(mode === "stove" ? ".ckrow" : ".ckstack");
    for (const r of shown) { if (!r.el || r.mode !== mode) { r.el = makeEl(r, mode); r.mode = mode; r.pot = new Pot(r.el.querySelector("svg"), r.job); } host.appendChild(r.el); }
    if (mode === "stove" && rest.length) host.insertAdjacentHTML("beforeend", `<span class="ckmore" title="${esc(rest.map(r => r.item.title).join(", "))}">+${rest.length}</span>`);
    rest.forEach(r => { r.el = r.pot = r.mode = null; });
    const x = box.querySelector(".ckstove > .ckx"); if (x) x.onclick = ev => { ev.stopPropagation(); hide(); };
  }
  // 2026-11-23 (user: "software optimizations ... so that it runs smoothly"): the pot draws every frame, but the words,
  // numbers and checklist around it only touch the page when they change (writing the same text 60 times a second made
  // the browser lay the page out again every frame)
  const put = (el, v, p = "textContent") => { if (el && el["__" + p] !== v) { el["__" + p] = v; el[p] = v; } };
  const putStyle = (el, k, v) => { if (el && el["__s" + k] !== v) { el["__s" + k] = v; el.style[k] = v; } };
  const putCls = (el, c, on) => { if (el && !!el.classList.contains(c) !== !!on) el.classList.toggle(c, !!on); };
  const q1 = (r, sel) => (r.q || (r.q = {}))[sel] !== undefined && r.q[sel] && r.q[sel].isConnected ? r.q[sel] : (r.q[sel] = r.el.querySelector(sel));
  function paint() {
    paintPill();
    for (const r of R.values()) {
      if (!r.pot || !r.el) continue;
      r.pot.draw();
      // the number is the exact share (the target, not the eased ring), and none when there's no share to show
      const S = r.pot.S, done = r.job.done, bad = r.job.failed, unk = !done && (r.job.unknown ?? r.item.progress == null);   // no share yet: no number
      const etaBox = q1(r, ".cketa");   // top right, level with the job name: about how long is left (user, 2026-11-23)
      if (etaBox) {
        const em = r.item.eta_s && !done ? Math.round(r.item.eta_s / 60) : 0;
        put(etaBox, !em ? "" : r.item.eta_long ? "soon" : em < 60 ? `~${em}m` : `~${Math.floor(em / 60)}h${String(em % 60).padStart(2, "0")}`);
        put(etaBox, em ? "Time left (estimate, from how long this kind of work took before)" : "", "title");
      }
      const pct = done ? (bad ? "✗" : "✓") : unk ? "…" : Math.round(r.job.target * 100) + "%";
      putCls(r.el, "done", done && !bad); putCls(r.el, "bad", bad); putCls(r.el, "unk", unk);
      if (r.mode === "single") {
        put(q1(r, ".ckjob"), r.item.title); put(q1(r, ".ckstep"), stepText(r));
        put(q1(r, ".ckstate span"), done ? (bad ? "Didn't finish" : "Done") : unk ? "Simmering" : STAGE[S.stage]); put(q1(r, ".ckstate b"), pct);
        const ok = q1(r, ".ckok"); put(ok, bad ? "✗" : "✓"); putCls(ok, "bad", bad); putCls(ok, "show", done && clock - r.job.doneAt > .9);
      } else if (r.mode === "stove") { put(q1(r, "b"), r.item.code); putCls(r.el, "sel", ST.sel === r.id);
        put(q1(r, "em"), pct); }   // under each pot: the share; the time left sits top right
      else { put(q1(r, ".ckt b"), r.item.title); put(q1(r, ".ckt span"), stepText(r)); put(q1(r, "em"), pct); }
      const bar = q1(r, ".ckbar i");
      if (bar) { putStyle(bar, "width", unk ? "" : (done ? 100 : Math.round(S.p * 1000) / 10) + "%"); putStyle(bar, "background", bad ? "var(--danger)" : unk ? "" : BAR[S.stage]); notches(bar.parentNode, r); }
      const clw = q1(r, ".ckclw"); if (clw) checklist(clw, r);
    }
    const h = document.querySelector("#ckroot .ckh");
    if (h) {
      const all = live(), cooking = all.filter(r => !r.job.done).length;
      put(h.firstChild, cooking ? `${cooking} job${cooking > 1 ? "s" : ""} cooking` : "All done", "nodeValue");
      put(h.querySelector("span"), all.length > cooking ? `${all.length - cooking} done` : "");
      const sel = R.get(ST.sel) || all.filter(r => !r.job.done).sort((a, b) => (b.pot ? b.pot.S.p : 0) - (a.pot ? a.pot.S.p : 0))[0] || all[0];
      const det = document.querySelector("#ckroot .ckdet");
      if (det) {
        let line = det.querySelector(".ckdl"), cl = det.querySelector(".ckclw");
        if (!line) { det.innerHTML = `<div class="ckdl"></div><div class="ckclw"></div>`; line = det.querySelector(".ckdl"); cl = det.querySelector(".ckclw"); }
        put(line, sel ? `<b>${esc(sel.item.title)}</b> · ${esc(stepText(sel))}` : "", "innerHTML");
        if (sel) checklist(cl, sel); else { cl.innerHTML = ""; cl._sig = ""; }
      }
    }
  }
  // 30 frames a second while peeak. is in front, 12 while you work in another app (it's still visible on a second screen),
  // none while it's minimized or hidden: the pot doesn't need 60 and the browser's own pausing is off for the Frame.io reader
  const potFps = () => document.hidden || window.__peeakAway ? 0 : document.hasFocus() ? 30 : 12;
  function frame(t) {
    const f = potFps();
    if (f && t - (ST.drawn || 0) >= 1000 / f - 2) { ST.drawn = t; tick(t); }
    ST.raf = R.size && on() && f ? requestAnimationFrame(frame) : 0; if (!ST.raf) ST.last = 0;
  }
  for (const ev of ["focus", "peeakback"]) addEventListener(ev, () => { kick(); if (ev === "peeakback") poll(); });
  document.addEventListener("visibilitychange", () => kick());
  function tick(t) {
    const dt = Math.max(0, Math.min(.1, (t - (ST.last || t)) / 1000)), now = Date.now(); ST.last = Math.max(ST.last || 0, t); clock += dt;   // time never runs backwards
    let gone = false;
    for (const [id, r] of R) {
      r.job.target = targetOf(r);
      if (r.doneAt) { const age = now - r.doneAt; if (age > 5600 && r.el) r.el.classList.add("ckleave"); if (age > 6000) { R.delete(id); GONE.set(id, now + 60000); if (ST.sel === id) ST.sel = null; gone = true; continue; } }
      if (r.pot) r.pot.update(dt);
    }
    if (gone) layout();
    paint();
  }
  function kick() { if (!ST.raf && R.size && on() && potFps()) ST.raf = requestAnimationFrame(frame); }
  async function poll() {
    clearTimeout(ST.poll);
    let wait = 2500;
    try {
      if (FULL) { merge(demoCooking().items); layout(); kick(); try { paint(); } catch (e) {} clearTimeout(ST.poll); ST.poll = setTimeout(poll, 1000); return; }   // ▶ Preview ▸ A full run
      const res = await fetch("/api/cooking");
      if (res.status === 404) wait = 60000;   // a server from before 1.0.3
      else if (res.ok) { const d = await res.json(); merge(d.items || []); layout(); kick(); try { paint(); } catch (e) {} wait = R.size ? 2000 : 4000; }   // the words and time left even when the animation is paused
    } catch (e) { wait = 10000; }
    for (const [id, exp] of GONE) if (Date.now() > exp) GONE.delete(id);
    // with the instant push (/api/cooking/wait) this read is only a fallback: every 5 s in front, every 30 s minimized
    clearTimeout(ST.poll);   // another poll() may have run while this one waited: one chain only (review 2026-11-25)
    ST.poll = setTimeout(poll, peeakAway() ? Math.max(wait, 30000) : Math.max(wait, 5000));
  }
  // three sample jobs that finish within a minute (Customization's "Try it", debug mode's "Sample: 3 jobs cooking"); nothing real runs
  const SAMPLES = [["CR-019 v4 · 2 notes", "CR-019", 22, ["Reading the notes", "Fixing in CapCut (v4)", "Sync and join checks", "Rendering previews", "Replying"]],
    ["CR-111 · new job", "CR-111", 36, ["Reading the brief", "Cutting the takes", "Captions and B-roll", "Strategist and QA", "Rendering previews"]],
    ["CR-007 · previews", "CR-007", 12, ["Rendering previews"]]];
  function sample() {
    const t0 = Date.now();
    SAMPLES.forEach(([title, code, dur, steps], i) => setTimeout(() => {
      const id = `sample|${t0}|${i}`, start = Date.now();
      const r = { id, first: start, stepAt: start, job: { target: 0, done: false, doneAt: 0, failed: false },
        item: { id, kind: "sample", code, title, project: "", step: 0, of: steps.length, text: "", progress: null, done: false } };
      r.sim = now => {
        const k = clamp((now - start) / (dur * 1000)), s = Math.min(steps.length - 1, Math.floor(k * steps.length));
        r.item.text = `Step ${s + 1} of ${steps.length} · ${steps[s]}`;
        if (k >= 1) { finish(r, false); r.item.text = "Done · ready to check"; if (UI.chime) chime(true); }   // a real job's ping comes from the notifications
        return k;
      };
      R.set(id, r); layout(); kick();
    }, i * 900));
  }
  poll();
  // instant: the server answers /api/cooking/wait the moment a job's file changes (Windows' change notices, 200 ms burst
  // gather), and the pot re-reads right then. The regular read above stays as a fallback for things that aren't files.
  (async function listen() {
    let v = -1;
    for (;;) {
      if (FULL) { await new Promise(r => setTimeout(r, 5000)); continue; }
      try {
        const res = await fetch(`/api/cooking/wait?v=${v}`);
        if (!res.ok) { await new Promise(r => setTimeout(r, 5000)); continue; }
        const d = await res.json();
        if (v !== -1 && d.v !== v) { if (on()) poll(); dispatchEvent(new CustomEvent("peeakfiles", { detail: d.codes || [] })); }
        v = d.v;
      } catch (e) { await new Promise(r => setTimeout(r, 3000)); }
    }
  })();
  return { sample, relayout: () => { ST.key = ""; ST.hidden = null; R.forEach(r => { r.el = r.pot = r.mode = null; }); layout(); kick(); }, count: () => R.size,
    step(ms) { let t = (ST.last || performance.now()); for (let i = 0; i < ms / 16; i++) { t += 16; tick(t); } return [...R.values()].map(r => `${r.item.code} ${r.job.done ? "done" : Math.round((r.pot ? r.pot.S.p : r.job.target) * 100) + "%"}`); } };   // for checking it by hand
})();