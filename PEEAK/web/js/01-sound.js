// ---------- ambient sound (user, 2026-11-20: "add ambient mode ... preferably rain sounds, or calm brook sounds") ----------
// Made live in the page with Web Audio (no audio files, nothing to license, never loops the same): soft Music (slow
// warm chords), Rain (a steady fall with droplets) or Brook (a burbling stream with small bubbles). 🌧 in the header turns
// it on and off; Tools ▸ Ambient sound picks which, and the volume. It fades out while the video plays, so it never
// covers the voice, and comes back when you pause.
const AMB_KINDS = [{ id: "lofi", name: "Lofi", icon: "🎧" }, { id: "lofirain", name: "Lofi + rain", icon: "🎧" }, { id: "music", name: "Music", icon: "♫" }, { id: "rain", name: "Rain", icon: "🌧" }, { id: "brook", name: "Brook", icon: "🏞" },
  // 2026-11-23 (user: "more lofi/ambient sounds in the player")
  { id: "ocean", name: "Ocean", icon: "🌊" }, { id: "fire", name: "Fireplace", icon: "🔥" }, { id: "night", name: "Night", icon: "🌙" },
  { id: "cafe", name: "Café", icon: "☕" }, { id: "vinyl", name: "Vinyl", icon: "💿" }];
UI.amb = Object.assign({ on: false, kind: "lofi", vol: 35, track: 0 }, UI.amb || {});
const AMB = { ctx: null, out: null, duck: null, nodes: [], timers: [], loops: [] };
function ambNoise(ctx, kind) {   // 6 s of noise: white, or brown (smoothed: deeper, like water)
  const n = ctx.sampleRate * 6, b = ctx.createBuffer(2, n, ctx.sampleRate);
  for (let ch = 0; ch < 2; ch++) { const d = b.getChannelData(ch); let last = 0; for (let i = 0; i < n; i++) { const w = Math.random() * 2 - 1; if (kind === "brown") { last = (last + 0.02 * w) / 1.02; d[i] = last * 3.5; } else d[i] = w; } }
  const s = ctx.createBufferSource(); s.buffer = b; s.loop = true; s.start(); AMB.nodes.push(s); return s;
}
function ambChain(...ns) { for (let i = 0; i < ns.length - 1; i++) ns[i].connect(ns[i + 1]); return ns[ns.length - 1]; }
function ambFilter(ctx, type, f, q) { const x = ctx.createBiquadFilter(); x.type = type; x.frequency.value = f; if (q != null) x.Q.value = q; return x; }
function ambGain(ctx, g) { const x = ctx.createGain(); x.gain.value = g; return x; }
function ambLfo(ctx, rate, depth, param) { const o = ctx.createOscillator(), g = ambGain(ctx, depth); o.frequency.value = rate; o.connect(g); g.connect(param); o.start(); AMB.nodes.push(o); }
function ambEvery(minMs, maxMs, fn) {   // one live timer per sound (AMB.loops), so nothing piles up over a long session
  const h = { id: 0 }; AMB.loops.push(h);
  const tick = () => { if (!AMB.loops.includes(h)) return; try { fn(); } catch (e) {} h.id = setTimeout(tick, minMs + Math.random() * (maxMs - minMs)); }; tick(); }
function ambReverb(ctx, secs) {
  const n = ctx.sampleRate * secs, b = ctx.createBuffer(2, n, ctx.sampleRate);
  for (let ch = 0; ch < 2; ch++) { const d = b.getChannelData(ch); for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, 2.6); }
  const c = ctx.createConvolver(); c.buffer = b; return c;
}
function ambBuild(kind, out = AMB.duck) {
  const ctx = AMB.ctx;
  if (kind === "lofi" || kind === "lofirain") {
    lofiStart(ctx, out);
    if (kind === "lofirain") { const g = ambGain(ctx, 0.45); g.connect(out); ambBuild("rain", g); }
    return;
  }
  if (kind === "rain") {
    ambChain(ambNoise(ctx), ambFilter(ctx, "highpass", 500), ambFilter(ctx, "lowpass", 6500), ambGain(ctx, 0.20), out);         // the hiss of the fall
    ambChain(ambNoise(ctx, "brown"), ambFilter(ctx, "lowpass", 420), ambGain(ctx, 0.55), out);                                  // the low wash
    const drops = ambGain(ctx, 1); drops.connect(out);
    ambEvery(15, 70, () => {                                                                                                     // droplets
      const t = ctx.currentTime, s = ctx.createBufferSource(), f = ambFilter(ctx, "bandpass", 1800 + Math.random() * 4200, 7), g = ambGain(ctx, 0);
      s.buffer = AMB.click; ambChain(s, f, g, drops);
      g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.10 + Math.random() * 0.22, t + 0.003); g.gain.exponentialRampToValueAtTime(0.0008, t + 0.05 + Math.random() * 0.05);
      s.start(t); s.stop(t + 0.12);
    });
  } else if (kind === "brook") {
    const a = ambFilter(ctx, "bandpass", 520, 0.9), b = ambFilter(ctx, "bandpass", 1350, 1.4);
    ambChain(ambNoise(ctx, "brown"), a, ambGain(ctx, 0.9), out); ambChain(ambNoise(ctx, "brown"), b, ambGain(ctx, 0.45), out);
    ambLfo(ctx, 0.13, 220, a.frequency); ambLfo(ctx, 0.31, 380, b.frequency);                                                 // the water moving
    const bub = ambGain(ctx, 1); ambChain(bub, ambFilter(ctx, "lowpass", 2600), out);
    ambEvery(70, 320, () => {                                                                                                    // bubbles and trickles
      const t = ctx.currentTime, o = ctx.createOscillator(), g = ambGain(ctx, 0), f0 = 260 + Math.random() * 520, d = 0.03 + Math.random() * 0.07;
      o.type = "sine"; o.frequency.setValueAtTime(f0, t); o.frequency.exponentialRampToValueAtTime(f0 * (1.6 + Math.random()), t + d);
      g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.035 + Math.random() * 0.05, t + 0.008); g.gain.exponentialRampToValueAtTime(0.0005, t + d + 0.04);
      ambChain(o, g, bub); o.start(t); o.stop(t + d + 0.06);
    });
  } else if (kind === "ocean") {   // waves rolling in and out: a deep swell with foam on top
    const swell = ambGain(ctx, 0.42), foam = ambGain(ctx, 0.05);
    ambChain(ambNoise(ctx, "brown"), ambFilter(ctx, "lowpass", 760), swell, out);
    ambChain(ambNoise(ctx), ambFilter(ctx, "highpass", 1800), ambFilter(ctx, "lowpass", 7000), foam, out);
    ambLfo(ctx, 0.075, 0.30, swell.gain); ambLfo(ctx, 0.118, 0.12, swell.gain);                                                 // two slow tides, never in step
    ambLfo(ctx, 0.075, 0.04, foam.gain); ambLfo(ctx, 0.118, 0.02, foam.gain);
  } else if (kind === "fire") {   // a fireplace: the low roar, quick crackles, now and then a pop
    ambChain(ambNoise(ctx, "brown"), ambFilter(ctx, "lowpass", 260), ambGain(ctx, 0.62), out);
    ambChain(ambNoise(ctx), ambFilter(ctx, "bandpass", 900, 0.6), ambGain(ctx, 0.012), out);
    const cr = ambGain(ctx, 1); cr.connect(out);
    ambEvery(25, 220, () => {
      const t = ctx.currentTime, s = ctx.createBufferSource(), f = ambFilter(ctx, "bandpass", 700 + Math.random() * 2600, 3), g = ambGain(ctx, 0);
      s.buffer = AMB.click; ambChain(s, f, g, cr);
      g.gain.setValueAtTime(0.05 + Math.random() * 0.20, t); g.gain.exponentialRampToValueAtTime(0.0006, t + 0.015 + Math.random() * 0.03);
      s.start(t); s.stop(t + 0.06);
    });
    ambEvery(1500, 5200, () => {   // a bigger pop
      const t = ctx.currentTime, s = ctx.createBufferSource(), g = ambGain(ctx, 0);
      s.buffer = AMB.click; ambChain(s, ambFilter(ctx, "lowpass", 2400), g, cr);
      g.gain.setValueAtTime(0.55, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.09); s.start(t); s.stop(t + 0.1);
    });
  } else if (kind === "night") {   // a warm night outside: a soft breeze and crickets
    const wind = ambGain(ctx, 0.20); ambChain(ambNoise(ctx, "brown"), ambFilter(ctx, "lowpass", 480), wind, out);
    ambLfo(ctx, 0.05, 0.12, wind.gain);
    const ck = ambGain(ctx, 1); ambChain(ck, ambFilter(ctx, "highpass", 3000), out);
    ambEvery(350, 1500, () => {
      const t0 = ctx.currentTime, f = 4100 + Math.random() * 800, n = 3 + Math.floor(Math.random() * 4), pan = ctx.createStereoPanner ? ctx.createStereoPanner() : null;
      if (pan) { pan.pan.value = Math.random() * 1.6 - 0.8; pan.connect(ck); }
      for (let i = 0; i < n; i++) {
        const t = t0 + i * 0.055, o = ctx.createOscillator(), g = ambGain(ctx, 0); o.type = "sine"; o.frequency.value = f;
        g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.012 + Math.random() * 0.01, t + 0.008); g.gain.linearRampToValueAtTime(0, t + 0.03);
        o.connect(g); g.connect(pan || ck); o.start(t); o.stop(t + 0.04);
      }
    });
  } else if (kind === "cafe") {   // a quiet café: a murmur of voices, cups and spoons now and then
    const a = ambGain(ctx, 0.30), b = ambGain(ctx, 0.16);
    ambChain(ambNoise(ctx, "brown"), ambFilter(ctx, "bandpass", 520, 0.8), a, out);
    ambChain(ambNoise(ctx, "brown"), ambFilter(ctx, "bandpass", 1350, 1.1), b, out);
    ambLfo(ctx, 0.9, 0.10, a.gain); ambLfo(ctx, 1.7, 0.07, b.gain); ambLfo(ctx, 0.23, 0.08, a.gain);                          // voices coming and going
    const cl = ambGain(ctx, 1); cl.connect(out);
    ambEvery(1800, 6500, () => {   // a cup on a saucer, a spoon
      const t = ctx.currentTime, f0 = 2300 + Math.random() * 2200;
      for (const [mul, lv] of [[1, 1], [2.76, 0.4], [5.4, 0.18]]) {
        const o = ctx.createOscillator(), g = ambGain(ctx, 0); o.type = "sine"; o.frequency.value = f0 * mul;
        g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.018 * lv, t + 0.004); g.gain.exponentialRampToValueAtTime(0.0002, t + 0.35 + Math.random() * 0.3);
        ambChain(o, g, cl); o.start(t); o.stop(t + 0.7);
      }
    });
  } else if (kind === "vinyl") {   // the end of a record: warm hiss, crackle and a faint hum, nothing else
    ambChain(ambNoise(ctx), ambFilter(ctx, "highpass", 2500), ambFilter(ctx, "lowpass", 9000), ambGain(ctx, 0.022), out);
    ambChain(ambNoise(ctx, "brown"), ambFilter(ctx, "lowpass", 180), ambGain(ctx, 0.25), out);
    const hum = ctx.createOscillator(), hg = ambGain(ctx, 0.006); hum.frequency.value = 60; hum.connect(hg); hg.connect(out); hum.start(); AMB.nodes.push(hum);
    ambEvery(40, 500, () => { const t = ctx.currentTime, s = ctx.createBufferSource(), g = ambGain(ctx, 0); s.buffer = AMB.click; ambChain(s, ambFilter(ctx, "highpass", 1200), g, out);
      g.gain.setValueAtTime(0.03 + Math.random() * 0.09, t); g.gain.exponentialRampToValueAtTime(0.0005, t + 0.012); s.start(t); s.stop(t + 0.03); });
    let rot = 0; AMB.timers.push(setInterval(() => { rot++; const t = ctx.currentTime, s = ctx.createBufferSource(), g = ambGain(ctx, 0); s.buffer = AMB.click;   // the tick once a turn (33⅓ rpm)
      ambChain(s, ambFilter(ctx, "bandpass", 900, 2), g, out); g.gain.setValueAtTime(0.10, t); g.gain.exponentialRampToValueAtTime(0.0005, t + 0.02); s.start(t); s.stop(t + 0.03); }, 1800));
  } else {   // music: slow warm chords through a long reverb, a soft note now and then
    const rev = ambReverb(ctx, 4.5), wet = ambGain(ctx, 0.55), dry = ambGain(ctx, 0.45), lp = ambFilter(ctx, "lowpass", 1400);
    ambChain(lp, dry, out); ambChain(lp, rev, wet, out);
    const CH = [[48, 55, 59, 64, 67], [45, 52, 57, 60, 64], [41, 48, 53, 57, 64], [43, 50, 55, 59, 62]], hz = m => 440 * Math.pow(2, (m - 69) / 12);
    let k = 0;
    const chord = () => {
      const t = ctx.currentTime, notes = CH[k++ % CH.length];
      for (const m of notes) for (const det of [-4, 4]) {
        const o = ctx.createOscillator(), g = ambGain(ctx, 0); o.type = "triangle"; o.frequency.value = hz(m); o.detune.value = det;
        g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.022, t + 3.2); g.gain.setValueAtTime(0.022, t + 7.5); g.gain.linearRampToValueAtTime(0, t + 11.5);
        ambChain(o, g, lp); o.start(t); o.stop(t + 12);
      }
    };
    chord(); AMB.timers.push(setInterval(chord, 9000));
    const PENTA = [72, 74, 76, 79, 81, 84];
    ambEvery(2500, 6500, () => {
      const t = ctx.currentTime, o = ctx.createOscillator(), g = ambGain(ctx, 0); o.type = "sine"; o.frequency.value = hz(PENTA[Math.floor(Math.random() * PENTA.length)]);
      g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.03, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0005, t + 2.2);
      ambChain(o, g, lp); o.start(t); o.stop(t + 2.3);
    });
  }
}
// ---------- lofi (user, 2026-11-20: "add lofi tracks ... like a looping 1 hour lofi with different tracks in it") ----------
// A playlist of 20 tracks (about an hour, then it loops), each made from its own seed: tempo, key, a jazzy chord
// progression, drum groove, bass line, sometimes a melody, all through a soft tape-like filter with vinyl crackle.
// Nothing is recorded or downloaded, so there is nothing to license when peeak. is shared. ⏭ skips to the next track.
const LOFI_N = 20;
function lofiRng(seed) { return () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
function lofiTrack(i) {
  const r = lofiRng(9173 + i * 7919), pick = a => a[Math.floor(r() * a.length)];
  const Q = { maj7: [0, 4, 7, 11], m7: [0, 3, 7, 10], dom9: [0, 4, 10, 14], m9: [0, 3, 10, 14], maj9: [0, 4, 11, 14], m11: [0, 3, 10, 17] };
  const PROGS = [[[2, "m9"], [7, "dom9"], [0, "maj9"], [9, "m7"]], [[0, "maj7"], [9, "m9"], [2, "m7"], [7, "dom9"]], [[0, "m9"], [5, "m7"], [10, "dom9"], [3, "maj7"]],
    [[5, "maj9"], [4, "m7"], [2, "m9"], [0, "maj7"]], [[9, "m9"], [5, "maj7"], [0, "maj9"], [7, "dom9"]], [[0, "m11"], [8, "maj7"], [5, "m9"], [7, "m7"]],
    [[0, "maj9"], [4, "m7"], [5, "maj7"], [5, "m9"]], [[2, "m11"], [5, "maj9"], [0, "maj7"], [0, "maj7"]]];
  const key = 48 + Math.floor(r() * 10), prog = pick(PROGS).map(([o, q]) => {
    const root = key + o; let ns = Q[q].map(x => root + x);
    ns = ns.map(n => { while (n > 71) n -= 12; while (n < 53) n += 12; return n; }).sort((a, b) => a - b);
    return { root: key + o - (key + o > 55 ? 24 : 12), notes: ns };
  });
  const A = ["rainy", "late", "quiet", "paper", "slow", "amber", "soft", "sleepy", "blue", "warm", "foggy", "velvet", "golden", "hazy", "lazy", "midnight", "sunday", "faded", "drift", "low"];
  const B = ["window", "bus ride", "notebook", "coffee", "streetlight", "cassette", "balcony", "rooftop", "polaroid", "garden", "subway", "letters", "sweater", "radio", "lanterns", "clouds", "harbor", "pages", "porch", "tram"];
  return { i, name: `${A[(i * 7 + 3) % 20]} ${B[(i * 11 + 5) % 20]}`, bpm: 68 + Math.floor(r() * 19), swing: 0.12 + r() * 0.14, prog, len: 150 + Math.floor(r() * 60),
    kick: pick([[0, 7, 10], [0, 8, 11], [0, 6, 10], [0, 10], [0, 3, 8, 10]]), hatEvery: pick([2, 2, 2, 1]), ghost: r() < 0.5, mel: r() < 0.65,
    bass: pick([[0, 8], [0, 6, 10], [0, 10, 14], [0, 7, 8]]), restrike: r() < 0.4, scale: [0, 2, 4, 7, 9].map(x => key + 24 + x) };
}
function lofiNoise(ctx) { if (!AMB.nbuf) { const n = Math.round(ctx.sampleRate * 0.4), b = ctx.createBuffer(1, n, ctx.sampleRate), d = b.getChannelData(0); for (let i = 0; i < n; i++) d[i] = Math.random() * 2 - 1; AMB.nbuf = b; } return AMB.nbuf; }
function lofiStart(ctx, out) {
  const hz = m => 440 * Math.pow(2, (m - 69) / 12);
  const shaper = ctx.createWaveShaper(), curve = new Float32Array(1024); for (let i = 0; i < 1024; i++) { const x = i / 511.5 - 1; curve[i] = Math.tanh(1.7 * x); } shaper.curve = curve;
  const bus = ambGain(ctx, 0.75), tape = ambFilter(ctx, "lowpass", 3300, 0.5); ambChain(bus, shaper, tape, ambGain(ctx, 0.9), out);
  ambLfo(ctx, 0.07, 500, tape.frequency);                                                               // a slow tape wobble in the tone
  ambChain(ambNoise(ctx), ambFilter(ctx, "highpass", 4000), ambGain(ctx, 0.010), out);                  // vinyl hiss
  ambEvery(60, 700, () => { const t = ctx.currentTime, sN = ctx.createBufferSource(), g = ambGain(ctx, 0); sN.buffer = AMB.click; ambChain(sN, ambFilter(ctx, "highpass", 1500), g, out);
    g.gain.setValueAtTime(0.02 + Math.random() * 0.05, t); g.gain.exponentialRampToValueAtTime(0.0005, t + 0.01); sN.start(t); sN.stop(t + 0.03); });   // crackle
  const keys = (m, t, d, vel) => {
    for (const [mul, lv] of [[1, 1], [2, 0.18], [3, 0.05]]) {
      const o = ctx.createOscillator(), g = ambGain(ctx, 0); o.type = "sine"; o.frequency.value = hz(m) * mul; o.detune.value = (Math.random() - 0.5) * 8;
      g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(vel * lv, t + 0.012); g.gain.exponentialRampToValueAtTime(Math.max(0.0004, vel * lv * 0.3), t + 1.1);
      g.gain.setValueAtTime(Math.max(0.0004, vel * lv * 0.3), t + d); g.gain.exponentialRampToValueAtTime(0.0001, t + d + 0.5); ambChain(o, g, bus); o.start(t); o.stop(t + d + 0.55);
    }
  };
  const bass = (m, t, d) => { const o = ctx.createOscillator(), g = ambGain(ctx, 0); o.type = "triangle"; o.frequency.value = hz(m);
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.32, t + 0.02); g.gain.setTargetAtTime(0.0001, t + d * 0.8, 0.08); ambChain(o, ambFilter(ctx, "lowpass", 380), g, bus); o.start(t); o.stop(t + d + 0.5); };
  const kick = t => { const o = ctx.createOscillator(), g = ambGain(ctx, 0); o.frequency.setValueAtTime(140, t); o.frequency.exponentialRampToValueAtTime(42, t + 0.13);
    g.gain.setValueAtTime(0.85, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.34); ambChain(o, g, bus); o.start(t); o.stop(t + 0.36); };
  const snare = (t, v) => { const sN = ctx.createBufferSource(), g = ambGain(ctx, 0); sN.buffer = lofiNoise(ctx); ambChain(sN, ambFilter(ctx, "bandpass", 1900, 0.7), g, bus);
    g.gain.setValueAtTime(0.32 * v, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.2); sN.start(t); sN.stop(t + 0.22);
    const o = ctx.createOscillator(), g2 = ambGain(ctx, 0); o.type = "triangle"; o.frequency.value = 185; g2.gain.setValueAtTime(0.10 * v, t); g2.gain.exponentialRampToValueAtTime(0.001, t + 0.08); ambChain(o, g2, bus); o.start(t); o.stop(t + 0.1); };
  const hat = (t, v) => { const sN = ctx.createBufferSource(), g = ambGain(ctx, 0); sN.buffer = lofiNoise(ctx); ambChain(sN, ambFilter(ctx, "highpass", 7200), g, bus);
    g.gain.setValueAtTime(0.09 * v, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.045); sN.start(t, Math.random() * 0.3); sN.stop(t + 0.05); };
  const lead = (m, t, d) => { const o = ctx.createOscillator(), g = ambGain(ctx, 0); o.type = "sine"; o.frequency.value = hz(m); ambLfoOnce(o.frequency, 5.2, 4, t, d);
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.07, t + 0.04); g.gain.exponentialRampToValueAtTime(0.001, t + d + 0.4); ambChain(o, g, bus); o.start(t); o.stop(t + d + 0.45); };
  function ambLfoOnce(param, rate, depth, t, d) { const o = ctx.createOscillator(), g = ambGain(ctx, depth); o.frequency.value = rate; o.connect(g); g.connect(param); o.start(t); o.stop(t + d + 0.5); }
  let T = lofiTrack(UI.amb.track % LOFI_N), step = 0, next = ctx.currentTime + 0.15, startAt = next;
  const L = AMB.lofi = { get track() { return T; }, skip: false };
  const play = (st, t) => {
    const spb = 60 / T.bpm, bar = Math.floor(st / 16), s = st % 16, ch = T.prog[bar % 4], intro = bar < 2, outro = t - startAt > T.len - 4 * spb * 2;
    if (s === 0) ch.notes.forEach((n, k) => keys(n, t + k * 0.012, spb * 4 - 0.05, 0.07));     // a light strum
    if (T.restrike && s === 10 && !intro) ch.notes.slice(1).forEach(n => keys(n, t, spb * 1.5, 0.04));
    if (intro) return;
    if (T.bass.includes(s)) bass(ch.root + (s === 14 ? 7 : 0), t, spb * (s === 0 ? 1.6 : 0.8));
    if (outro) { if (s % 4 === 0) hat(t, 0.6); return; }
    if (T.kick.includes(s)) kick(t);
    if (s === 4 || s === 12) snare(t, 1);
    if (T.ghost && s === 15 && Math.random() < 0.4) snare(t, 0.3);
    if (s % T.hatEvery === 0) hat(t, s % 4 === 0 ? 1 : 0.55 + Math.random() * 0.3);
    if (T.mel && bar >= 4 && s % 2 === 0 && Math.random() < 0.16) lead(T.scale[Math.floor(Math.random() * T.scale.length)], t, spb * (Math.random() < 0.5 ? 1 : 0.5));
  };
  const nextTrack = () => { UI.amb.track = (T.i + 1) % LOFI_N; saveUI(); T = lofiTrack(UI.amb.track); step = 0; startAt = next = Math.max(next, ctx.currentTime) + 60 / T.bpm; ambSync(); };
  L.next = () => { L.skip = true; };
  AMB.timers.push(setInterval(() => {
    if (L.skip) { L.skip = false; next = ctx.currentTime + 0.05; nextTrack(); }
    while (next < ctx.currentTime + 0.3) {
      const spb = 60 / T.bpm;
      play(step, next + (step % 2 ? T.swing * spb / 2 : 0));
      next += spb / 4; step++;
      if (next - startAt > T.len) nextTrack();
    }
  }, 60));
  ambSync();
}
function ambVolume() { return Math.pow((UI.amb.vol || 0) / 100, 2) * 0.9; }
function ambDuckNow(fast) { if (!AMB.ctx) return; const t = AMB.ctx.currentTime, playing = !v.paused && !v.ended; AMB.duck.gain.cancelScheduledValues(t); AMB.duck.gain.setTargetAtTime(playing ? 0 : 1, t, fast ? 0.05 : playing ? 0.15 : 0.8); }
function ambStop() {
  AMB.timers.forEach(x => { clearTimeout(x); clearInterval(x); }); AMB.timers = [];
  AMB.loops.forEach(h => clearTimeout(h.id)); AMB.loops = [];
  if (AMB.ctx) { const c = AMB.ctx; AMB.out.gain.setTargetAtTime(0, c.currentTime, 0.25); setTimeout(() => c.close(), 900); }
  AMB.ctx = null; AMB.nodes = []; AMB.lofi = null;
}
function ambStart() {
  ambStop();
  const ctx = AMB.ctx = new (window.AudioContext || window.webkitAudioContext)();
  AMB.out = ambGain(ctx, 0); AMB.duck = ambGain(ctx, 1); AMB.duck.connect(AMB.out); AMB.out.connect(ctx.destination);
  AMB.click = ctx.createBuffer(1, Math.round(ctx.sampleRate * 0.03), ctx.sampleRate); const cd = AMB.click.getChannelData(0); for (let i = 0; i < cd.length; i++) cd[i] = (Math.random() * 2 - 1) * (1 - i / cd.length);
  ambBuild(UI.amb.kind);
  AMB.out.gain.setTargetAtTime(ambVolume(), ctx.currentTime, 1.2);   // fades in
  ambDuckNow(true);
  if (ctx.state === "suspended") { const go = () => { ctx.resume(); removeEventListener("pointerdown", go, true); removeEventListener("keydown", go, true); }; addEventListener("pointerdown", go, true); addEventListener("keydown", go, true); }
}
function ambSync() {
  const k = AMB_KINDS.find(x => x.id === UI.amb.kind) || AMB_KINDS[1];
  $("#ambbtn").classList.toggle("on", !!UI.amb.on); $("#ambbtn").textContent = k.icon;
  $("#ambbtn").title = `Ambient sound: ${k.name}, ${UI.amb.on ? "on (fades out while the video plays)" : "off"} · Tools ▸ Ambient sound picks one of ${AMB_KINDS.length}${(() => { try { return ` · ${keyLook(keyOf("amb"))} turns it on and off`; } catch (e) { return ""; } })()}`;   // the key helpers load later
  $("#ambkindval").textContent = k.name; $("#ambicon").textContent = k.icon; $("#ambvol").value = UI.amb.vol;
  const lofi = UI.amb.kind === "lofi" || UI.amb.kind === "lofirain", T = lofi ? lofiTrack(UI.amb.track % LOFI_N) : null;
  $("#lofirow").style.display = lofi ? "flex" : "none";
  if (T) { $("#lofiname").textContent = `${String(T.i + 1).padStart(2, "0")} / ${LOFI_N} · ${T.name}`; $("#lofiname").title = `${T.bpm} bpm · about ${Math.round(T.len / 60)} min · the playlist is about an hour, then it loops`;
    if (UI.amb.on) $("#ambbtn").title = `Ambient: ${k.name}, on · now: ${T.name} (${T.i + 1}/${LOFI_N}) · fades out while the video plays`; }
}
function ambSet(on) { UI.amb.on = on; saveUI(); if (on) ambStart(); else ambStop(); ambSync(); }
$("#ambbtn").onclick = () => { ambSet(!UI.amb.on); toast(UI.amb.on ? `Ambient: ${AMB_KINDS.find(x => x.id === UI.amb.kind).name}` : "Ambient off", 1300); };
$("#ambkind").onclick = () => { const i = AMB_KINDS.findIndex(x => x.id === UI.amb.kind); UI.amb.kind = AMB_KINDS[(i + 1) % AMB_KINDS.length].id; saveUI(); if (UI.amb.on) ambStart(); ambSync(); };
$("#ambvol").oninput = e => { UI.amb.vol = +e.target.value; saveUI(); if (AMB.ctx) AMB.out.gain.setTargetAtTime(ambVolume(), AMB.ctx.currentTime, 0.1); };
$("#ambvolrow").addEventListener("click", e => e.stopPropagation());
$("#lofinext").onclick = e => { e.stopPropagation(); if (UI.amb.on && AMB.lofi && AMB.ctx) AMB.lofi.next(); else { UI.amb.track = (UI.amb.track + 1) % LOFI_N; saveUI(); ambSync(); } };
["play", "playing", "pause", "ended"].forEach(ev => v.addEventListener(ev, () => ambDuckNow(false)));
ambSync(); if (UI.amb.on) ambStart();
// inside the peeak. app the palette is also kept in its settings file (%APPDATA%\peeak\settings.json): it survives a port
// change, and the tray's Palette menu uses it. The app's copy wins at start.
window.addEventListener("pywebviewready", async () => {
  const api = window.pywebview && window.pywebview.api;
  if (!api) return;
  window.peeakSavePalette = p => { try { api.save_palette(p); } catch (e) {} };
  try {
    const s = await api.get_palette();
    if (s && PALETTES.some(p => p.id === s.id)) { PAL.id = s.id; Object.assign(PAL.custom, s.custom || {}); if (s.calm === false || s.calm === true) PAL.calm = s.calm; if (["classic", "glass", "material"].includes(s.style)) PAL.style = s.style; PAL.lite = !!s.lite; syncCalm(); try { localStorage.setItem(PAL_KEY, JSON.stringify(PAL)); } catch (e) {} showPal(PAL.id); }
    else savePal();
  } catch (e) {}
});
// debug mode state; the log itself runs all the time, so it already holds what led up to a problem
const DBG = { on: false, log: [], filter: "all", lanesMs: 0, seekMs: 0, seeks: 0, slowSeeks: 0, seekT0: 0, srv: null, build0: null, timer: null,
              picking: false, parts: [], lastF: -1, lastFrameDraw: 0, demoUntil: 0 };
const verNum = n => { const m = (n || "").match(/\bv(\d+)$/); return m ? +m[1] : 1; };
const verLabel = n => (n || "").endsWith("/prev") ? "previous render" : ((n || "").match(/(v\d+)$/) || [, n])[1];
function shortTime(s) {
  if (!s) return "-";
  const d = new Date(), today = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  return s.startsWith(today) ? s.slice(11, 16) : s.slice(5, 16);
}
function ageMin(stamp) { const t = new Date(String(stamp).replace(" ", "T")); return isNaN(t) ? 1e9 : (Date.now() - t.getTime()) / 60000; }
function toast(msg, ms = 2600) { const t = $("#toast"); t.textContent = msg; t.style.display = "block"; clearTimeout(t._t); t._t = setTimeout(() => t.style.display = "none", ms); }
const inApp = () => !!(window.pywebview && window.pywebview.api && window.pywebview.api.test_ping);
function chime(demo) {   // two soft notes when a fix is ready; inside the app, the app's ping does it (also with the window hidden)
  if (inApp()) { if (demo) try { window.pywebview.api.test_ping(); } catch (e) {} return; }
  try {
    const ac = chime.ac || (chime.ac = new (window.AudioContext || window.webkitAudioContext)());
    if (ac.state === "suspended") ac.resume();
    const t0 = ac.currentTime + 0.02;
    [[880, 0], [1318.5, 0.13]].forEach(([fq, dt]) => {
      const o = ac.createOscillator(), gn = ac.createGain();
      o.type = "sine"; o.frequency.value = fq; o.connect(gn); gn.connect(ac.destination);
      gn.gain.setValueAtTime(0.0001, t0 + dt); gn.gain.exponentialRampToValueAtTime(0.16, t0 + dt + 0.02); gn.gain.exponentialRampToValueAtTime(0.0001, t0 + dt + 0.45);
      o.start(t0 + dt); o.stop(t0 + dt + 0.5);
    });
  } catch (e) {}
}
addEventListener("pointerdown", () => { try { if (!chime.ac) chime.ac = new (window.AudioContext || window.webkitAudioContext)(); else if (chime.ac.state === "suspended") chime.ac.resume(); } catch (e) {} }, { once: true });