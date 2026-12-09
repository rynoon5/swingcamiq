/* Clay mannequin that demonstrates a drill. Pose data lives in static/drills.json.
   World axes (cm): x toward the target, y up, z toward the ball. A right-handed golfer; lefties are mirrored. */
(function (root) {
  const R = Math.PI / 180;
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]], sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const len = a => Math.hypot(a[0], a[1], a[2]), norm = a => mul(a, 1 / (len(a) || 1));
  const rot = (v, k, t) => add(add(mul(v, Math.cos(t)), mul(cross(k, v), Math.sin(t))), mul(k, dot(k, v) * (1 - Math.cos(t))));
  const lerp = (a, b, u) => add(a, mul(sub(b, a), u));

  const BONES = { upper: 30, fore: 27, thigh: 46, shin: 46 };
  const BALL = [-1, 1, 82];
  const DEFAULTS = { lAnk: [22, 8, 0], lToe: [30, 1, 20], tAnk: [-22, 8, 0], tToe: [-30, 1, 20],
                     lkp: [0.15, 0, 1], tkp: [-0.15, 0, 1], clubLen: 90 };
  const CLAY = { fill: '#d6cfc2', hi: '#fbf8f2', hw: 0.55, dot: '#f0a020', hg: ['#fbf8f2', '#b9b1a2'],
                 bg: ['#1e2b24', '#0a110d'], ground: '#2d4a3a', club: '#aeb7b3', prop: '#d0602f', propDark: '#7c3417' };

  // Two-bone reach: elbow/knee position for a limb from S to H, bending toward pole
  function ik(S, H, a, b, pole) {
    const d = sub(H, S), dist = Math.max(1, Math.min(len(d), a + b - 0.01)), n = norm(d);
    const x = (a * a - b * b + dist * dist) / (2 * dist), r = Math.sqrt(Math.max(0, a * a - x * x));
    const p = norm(sub(pole, mul(n, dot(pole, n))));
    return [add(add(S, mul(n, x)), mul(p, r)), dist < len(d) ? add(S, mul(n, dist)) : H];  // reachable: end exactly on target
  }

  // Every optional field filled in, so poses can be blended field by field
  function fill(p) {
    const q = Object.assign({}, DEFAULTS, p);
    q.lHand = p.lHand || p.hands; q.tHand = p.tHand || p.hands;
    q.club = norm(p.club === 'ball' ? sub(BALL, q.lHand) : p.club);
    if (p.club === 'ball' && p.clubLen === undefined) q.clubLen = len(sub(BALL, q.lHand));  // clubhead sits on the ball
    delete q.hands;
    return q;
  }

  function build(pose) {
    const p = fill(pose);
    const P0 = p.pel, yw = p.py * R, hr = [Math.cos(yw), 0, -Math.sin(yw)];
    const lHip = add(P0, mul(hr, 10)), tHip = add(P0, mul(hr, -10));
    const sb = p.sb * R, fb = p.fb * R;
    const dir = norm([-Math.sin(sb), Math.cos(sb) * Math.cos(fb), Math.cos(sb) * Math.sin(fb)]);
    const r = rot(norm(sub([1, 0, 0], mul(dir, dir[0]))), dir, p.ty * R);
    const chest = add(P0, mul(dir, 38)), neck = add(P0, mul(dir, 48));
    const head = add(add(P0, mul(dir, 66)), mul(cross(r, dir), -4));
    const lS = add(neck, mul(r, 18)), tS = add(neck, mul(r, -18));
    if (p.chestClub) {  // arms crossed, club held flat across the chest: it turns with the chest
      const mid = add(lerp(chest, neck, 0.6), mul(cross(r, dir), -12));
      p.lHand = add(mid, mul(r, -8)); p.tHand = add(mid, mul(r, 8));
      p.club = r; p.clubLen = 56; p.grip = add(mid, mul(r, -28));
    }
    const [lE, lH] = ik(lS, p.lHand, BONES.upper, BONES.fore, [0.1, -1, 0.4]);
    const [tE, tH] = ik(tS, p.tHand, BONES.upper, BONES.fore, [-0.15, -1, 0.15]);
    const [lK, lA] = ik(lHip, p.lAnk, BONES.thigh, BONES.shin, p.lkp);
    const [tK, tA] = ik(tHip, p.tAnk, BONES.thigh, BONES.shin, p.tkp);
    const grip = p.grip || p.lHand, C = p.clubLen > 0 ? add(grip, mul(p.club, p.clubLen)) : null;
    return { P0, lHip, tHip, chest, neck, head, lS, tS, lE, lH, tE, tH, lK, lA, tK, tA,
             lToe: p.lToe, tToe: p.tToe, grip, C, dir };
  }

  function project(v, view) {
    return view === 'down-the-line' ? [v[2], 200 - v[1], -v[0]] : [v[0], 200 - v[1], v[2]];
  }

  // Blend keyframes: Catmull-Rom tangents, zero tangents at holds (a pose repeated in the timeline)
  function poseAt(drill, t) {
    const K = drill.poses.timeline, keys = drill.poses.keys;
    const P = K.map(k => fill(keys[k[1]]));
    const blendable = v => typeof v === 'number' || (Array.isArray(v) && v.length === 3);
    // fields every pose has as numbers blend; anything else (flags, a field only some poses set) comes from the nearer key
    const names = Object.keys(P[0]).filter(n => P.every(q => blendable(q[n])));
    const flat = q => names.flatMap(n => Array.isArray(q[n]) ? q[n] : [q[n]]);
    const unflat = (a, near) => { const o = Object.assign({}, near); let i = 0;
      for (const n of names) { if (Array.isArray(P[0][n])) { o[n] = a.slice(i, i + 3); i += 3; } else o[n] = a[i++]; }
      o.club = norm(o.club); return o; };
    const F = P.map(flat);
    const tan = i => (i <= 0 || i >= K.length - 1 || K[i - 1][1] === K[i][1] || K[i + 1][1] === K[i][1])
      ? F[i].map(() => 0) : F[i].map((v, j) => (F[i + 1][j] - F[i - 1][j]) / (K[i + 1][0] - K[i - 1][0]));
    let i = 0; while (i < K.length - 2 && t >= K[i + 1][0]) i++;
    if (K[i][1] === K[i + 1][1] || t <= K[i][0]) return unflat(F[i].slice(), P[i]);
    const h = K[i + 1][0] - K[i][0], u = Math.min(1, (t - K[i][0]) / h);
    const h00 = 2 * u ** 3 - 3 * u ** 2 + 1, h10 = u ** 3 - 2 * u ** 2 + u, h01 = -2 * u ** 3 + 3 * u ** 2, h11 = u ** 3 - u ** 2;
    const T0 = tan(i), T1 = tan(i + 1);
    return unflat(F[i].map((p0, j) => h00 * p0 + h10 * h * T0[j] + h01 * F[i + 1][j] + h11 * h * T1[j]), u < 0.5 ? P[i] : P[i + 1]);
  }

  // Where a prop sits for this skeleton; `at` names a body anchor, otherwise `pos` is a world point
  function anchor(s, at, pos) {
    if (at === 'trail-arm') return add(add(s.tS, mul(sub(s.tE, s.tS), 0.3)), mul(sub(s.chest, s.tS), 0.18));
    if (at === 'lead-arm') return add(add(s.lS, mul(sub(s.lE, s.lS), 0.3)), mul(sub(s.chest, s.lS), 0.18));
    if (at === 'chest') return s.chest;
    if (at === 'hands') return s.grip;
    return pos || [0, 2, 30];
  }

  function svg(pose, opts) {
    opts = opts || {};
    const view = opts.view === 'down-the-line' ? 'down-the-line' : 'face-on', t = opts.t || 0;
    const s = build(pose);
    const f = n => n.toFixed(1), P = v => project(v, view);
    const items = [], I = (d, html) => items.push([d, html]);
    const cap = (a, b, w, dotEnd) => {
      const A = P(a), B = P(b), o = w * 0.16, xy = `x1="${f(A[0])}" y1="${f(A[1])}" x2="${f(B[0])}" y2="${f(B[1])}" stroke-linecap="round"`;
      return `<line ${xy} stroke="${CLAY.fill}" stroke-width="${f(w)}"/>` +
        `<line x1="${f(A[0] - o)}" y1="${f(A[1] - o)}" x2="${f(B[0] - o)}" y2="${f(B[1] - o)}" stroke-linecap="round" stroke="${CLAY.hi}" stroke-width="${f(w * CLAY.hw)}" opacity=".85"/>` +
        (dotEnd ? `<circle cx="${f(B[0])}" cy="${f(B[1])}" r="2.8" fill="${CLAY.dot}"/>` : '');
    };
    const seg = (a, b, w, dt) => I((P(a)[2] + P(b)[2]) / 2, cap(a, b, w, dt));
    const ball = (c, r, fillC) => { const p = P(c); return `<circle cx="${f(p[0])}" cy="${f(p[1])}" r="${r}" fill="${fillC}"/>`; };

    seg(s.tHip, s.tK, 15, true); seg(s.tK, s.tA, 12); seg(s.tA, s.tToe, 9);
    seg(s.lHip, s.lK, 15, true); seg(s.lK, s.lA, 12); seg(s.lA, s.lToe, 9);
    seg(s.tHip, s.lHip, 21); seg(s.tS, s.lS, 13); seg(s.P0, s.chest, 26);
    I(P(s.neck)[2], cap(s.chest, s.head, 8));
    I(P(s.head)[2] + 0.5, ball(s.head, 11, 'url(#hg)'));
    seg(s.tS, s.tE, 10, true); seg(s.tE, s.tH, 9);
    seg(s.lS, s.lE, 10, true); seg(s.lE, s.lH, 9);
    I(P(s.lH)[2] + 1, ball(s.lH, 4.6, CLAY.fill));
    if (len(sub(s.lH, s.tH)) > 4) I(P(s.tH)[2] + 1, ball(s.tH, 4.6, CLAY.fill));
    if (s.C) {
      const A = P(s.grip), B = P(s.C);
      I((A[2] + B[2]) / 2 - 0.3, `<line x1="${f(A[0])}" y1="${f(A[1])}" x2="${f(B[0])}" y2="${f(B[1])}" stroke="#2c3330" stroke-width="3.4" stroke-linecap="round"/><line x1="${f(A[0])}" y1="${f(A[1])}" x2="${f(B[0])}" y2="${f(B[1])}" stroke="${CLAY.club}" stroke-width="2" stroke-linecap="round"/><circle cx="${f(B[0])}" cy="${f(B[1])}" r="3.6" fill="#59615e"/>`);
    }

    for (const pr of opts.props || []) {
      if (t < (pr.from ?? 0) || t >= (pr.to ?? Infinity)) continue;
      let c = anchor(s, pr.at, pr.pos);
      if (pr.drop) { // falls from its anchor to pos between drop[0] and drop[1]
        const u = Math.min(1, Math.max(0, (t - pr.drop[0]) / (pr.drop[1] - pr.drop[0])));
        c = lerp(c, pr.pos || [-14, 2, 30], u * u);
      }
      const p = P(c), tag = `data-prop="${pr.type}"`;
      let html = '';
      if (pr.type === 'towel') html = `<rect ${tag} x="${f(p[0] - 5.5)}" y="${f(p[1] - 3.5)}" width="11" height="7" rx="2.2" fill="${CLAY.prop}" stroke="${CLAY.propDark}" stroke-width=".9" transform="rotate(-30 ${f(p[0])} ${f(p[1])})"/>`;
      else if (pr.type === 'headcover' || pr.type === 'headcover-ground') html = `<ellipse ${tag} cx="${f(p[0])}" cy="${f(p[1])}" rx="6" ry="4" fill="${CLAY.prop}" stroke="${CLAY.propDark}" stroke-width=".9"/>`;
      else if (pr.type === 'gate') { const q = P(pr.pos2 || c); html = `<g ${tag}><ellipse cx="${f(p[0])}" cy="${f(p[1])}" rx="5" ry="3.5" fill="${CLAY.prop}"/><ellipse cx="${f(q[0])}" cy="${f(q[1])}" rx="5" ry="3.5" fill="${CLAY.prop}"/></g>`; }
      else if (pr.type === 'wall') { const q = P(pr.pos2 || c), x = Math.min(p[0], q[0]), w = Math.max(5, Math.abs(q[0] - p[0])), y = Math.min(p[1], q[1]);
        html = `<rect ${tag} x="${f(x)}" y="${f(y)}" width="${f(w)}" height="${f(Math.abs(q[1] - p[1]))}" fill="#3b4a42" opacity=".75"/>`; }
      else if (pr.type === 'hole') html = `<ellipse ${tag} cx="${f(p[0])}" cy="${f(p[1])}" rx="5" ry="1.8" fill="#050a07"/>`;
      else if (pr.type === 'stick') { const q = P(pr.pos2 || c); html = `<line ${tag} x1="${f(p[0])}" y1="${f(p[1])}" x2="${f(q[0])}" y2="${f(q[1])}" stroke="#e8c34a" stroke-width="1.8" stroke-linecap="round"/>`; }
      else if (pr.type === 'tee') html = `<line ${tag} x1="${f(p[0])}" y1="${f(p[1])}" x2="${f(p[0])}" y2="${f(p[1] - 4)}" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/>`;
      else if (pr.type === 'coin') html = `<ellipse ${tag} cx="${f(p[0])}" cy="${f(p[1])}" rx="3" ry="1.2" fill="#e8c34a"/>`;
      else if (pr.type === 'ball') html = `<circle ${tag} cx="${f(p[0])}" cy="${f(p[1] - 1)}" r="2.6" fill="#fff"/>`;
      else if (pr.type === 'bag') html = `<rect ${tag} x="${f(p[0] - 8)}" y="${f(p[1] - 14)}" width="16" height="14" rx="3" fill="${CLAY.prop}" stroke="${CLAY.propDark}"/>`;
      else if (pr.type === 'chair') html = `<path ${tag} d="M${f(p[0])} ${f(p[1])} v-46 M${f(p[0] - 10)} ${f(p[1])} v-24 h10" stroke="#8a6a4a" stroke-width="2.4" fill="none" stroke-linecap="round"/>`;
      I(p[2] + (pr.at ? 2 : -50), html);
    }

    items.sort((a, b) => a[0] - b[0]);
    const vb = view === 'face-on' ? [-100, -2, 200, 212] : [-62, -2, 200, 212];
    const cx = vb[0] + vb[2] / 2, bp = P(BALL), id = Math.random().toString(36).slice(2, 8);
    const scene = `<rect x="-200" y="-10" width="500" height="240" fill="url(#bg${id})"/>` +
      `<ellipse cx="${view === 'face-on' ? 0 : 10}" cy="201" rx="${view === 'face-on' ? 55 : 45}" ry="5" fill="#081810" opacity=".6"/>` +
      `<line x1="-200" y1="200" x2="300" y2="200" stroke="${CLAY.ground}" stroke-width=".8"/>` +
      (pose.noBall ? '' : `<circle cx="${f(bp[0])}" cy="${f(bp[1] - 1)}" r="2.6" fill="#fff"/>`) +
      items.map(i => i[1]).join('').split('url(#hg)').join(`url(#hg${id})`);
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${vb.join(' ')}" aria-hidden="true">` +
      `<defs><radialGradient id="hg${id}" cx=".35" cy=".3" r=".85"><stop offset="0" stop-color="${CLAY.hg[0]}"/><stop offset="1" stop-color="${CLAY.hg[1]}"/></radialGradient>` +
      `<linearGradient id="bg${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${CLAY.bg[0]}"/><stop offset="1" stop-color="${CLAY.bg[1]}"/></linearGradient></defs>` +
      (opts.lefty ? `<g transform="translate(${2 * cx} 0) scale(-1 1)">${scene}</g>` : scene) + `</svg>`;
  }

  function render(el, pose, opts) { el.innerHTML = svg(pose, opts); }

  const escText = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);

  // The drill card: a looping animation (unless reduced motion) and three captioned stills
  function drawDrill(el, drill, opts) {
    opts = opts || {};
    const P = drill.poses, view = opts.view, lefty = !!opts.lefty;
    const panels = P.panels.map(([name, caption, t]) =>
      `<figure class="dp-panel" role="img" aria-label="${escText(caption)}">${svg(P.keys[name], { view, lefty, props: P.props, t: t || 0 })}<figcaption>${escText(caption)}</figcaption></figure>`).join('');
    el.innerHTML = (opts.reducedMotion ? '' :
      `<div class="dp-stage" role="img" aria-label="${escText('Animation of the ' + drill.name + ' drill. Tap to pause.')}"><div class="dp-svg"></div><div class="dp-label"></div></div>`) +
      `<div class="dp-panels">${panels}</div>`;
    if (opts.reducedMotion || typeof requestAnimationFrame === 'undefined') return { stop() {} };
    const stage = el.querySelector('.dp-svg'), label = el.querySelector('.dp-label');
    let raf = null, start = null, paused = false, pausedAt = 0, lastLabel = '';
    const frame = ts => {
      if (start === null) start = ts;
      const t = ((ts - start) / 1000) % P.loop;
      render(stage, poseAt(drill, t), { view, lefty, props: P.props, t });
      const lab = (P.labels || []).filter(l => l[0] <= t).pop();
      if (lab && lab[1] !== lastLabel) { label.textContent = lab[1]; lastLabel = lab[1]; }
      raf = requestAnimationFrame(frame);
    };
    el.querySelector('.dp-stage').addEventListener('click', () => {
      if (paused) { start = performance.now() - pausedAt; paused = false; raf = requestAnimationFrame(frame); }
      else { cancelAnimationFrame(raf); pausedAt = performance.now() - start; paused = true; }
    });
    raf = requestAnimationFrame(frame);
    return { stop() { cancelAnimationFrame(raf); } };
  }

  const api = { BONES, BALL, fill, build, project, poseAt, svg, render, drawDrill };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Mannequin = api;
})(typeof window !== 'undefined' ? window : this);
