// Run by tests/test_mannequin.py: node tests/js/mannequin_check.js
const assert = require('node:assert');
const path = require('node:path');
const M = require(path.join(__dirname, '..', '..', 'static', 'mannequin.js'));

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const close = (a, b, tol = 0.5) => assert.ok(Math.abs(a - b) <= tol, `${a} != ${b}`);

const address = { pel: [0, 92, -17], py: 0, ty: 0, fb: 43, sb: 7, hands: [3, 80, 40], club: 'ball' };
const top = { pel: [-2, 92, -17], py: -35, ty: -78, fb: 42, sb: 9, hands: [-45, 130, 28], club: [0.15, 0.95, -0.25] };

// bone lengths hold at address and at a three-quarter top
for (const p of [address, top]) {
  const s = M.build(p);
  close(dist(s.lS, s.lE), M.BONES.upper); close(dist(s.lE, s.lH), M.BONES.fore);
  close(dist(s.tS, s.tE), M.BONES.upper); close(dist(s.tE, s.tH), M.BONES.fore);
  close(dist(s.lHip, s.lK), M.BONES.thigh); close(dist(s.lK, s.lA), M.BONES.shin);
  close(dist(s.tHip, s.tK), M.BONES.thigh); close(dist(s.tK, s.tA), M.BONES.shin);
  // the grip end of the club is the hands point
  assert.deepStrictEqual(s.grip, s.lH);
  assert.ok(s.C, 'club drawn');
}

// address club points at the ball
const sa = M.build(address);
close(dist(sa.C, M.BALL), 0.01, 0.01);

// with no foot override the lead ankle stays planted between poses
assert.deepStrictEqual(M.build(address).lA, M.build(top).lA);

// feet together builds without NaN
const together = M.build({ ...address, lAnk: [5, 8, 0], lToe: [10, 1, 20], tAnk: [-5, 8, 0], tToe: [-10, 1, 20] });
assert.ok(Object.values(together).flat().every(v => typeof v !== 'number' || Number.isFinite(v)));
assert.ok(together.lA.every(Number.isFinite) && together.tK.every(Number.isFinite));

// clubLen 0: no club segment
assert.strictEqual(M.build({ ...address, clubLen: 0 }).C, null);

// split hands give two different wrists
const split = M.build({ ...address, tOff: 16, leadReach: 0.78 });
assert.ok(dist(split.lH, split.tH) > 5);

// projection
const d = M.project([10, 0, 5], 'down-the-line'); close(d[0], 5, 1e-9); close(d[2], -10, 1e-9);
const f = M.project([10, 0, 5], 'face-on'); close(f[0], 10, 1e-9); close(f[2], 5, 1e-9);

// poseAt equals the held pose exactly during a hold
const drill = { poses: { keys: { a: address, t: top }, timeline: [[0, 'a'], [1, 'a'], [2, 't'], [3, 't'], [4, 'a']] } };
const held = M.poseAt(drill, 2.5), want = M.fill(top);
for (const k of Object.keys(want)) assert.deepStrictEqual(held[k], want[k], k);
const mid = M.poseAt(drill, 1.5);
assert.ok(mid.py < 0 && mid.py > -35);

// render returns SVG markup and mirrors for lefties
const svg = M.svg(address, { view: 'face-on' });
assert.ok(svg.startsWith('<svg') && svg.includes('viewBox'));
assert.ok(M.svg(address, { view: 'face-on', lefty: true }).includes('scale(-1 1)'));
assert.ok(M.svg(address, { view: 'down-the-line', props: [{ type: 'towel', at: 'trail-arm' }] }).includes('data-prop="towel"'));
// club held across the chest turns with the chest and both hands sit on it
const cc0 = M.build({ ...address, chestClub: true }), cc1 = M.build({ ...address, ty: -80, chestClub: true });
assert.ok(cc0.C && Math.abs(cc0.C[1] - cc0.grip[1]) < 15, 'club roughly level across the chest');
assert.ok(dist(cc0.C, cc1.C) > 20, 'chest club turns with the chest');
assert.ok(dist(cc0.lH, cc0.tH) > 5);
// wall shows in both views; hole is a prop
for (const v of ['face-on', 'down-the-line'])
  assert.ok(M.svg(address, { view: v, props: [{ type: 'wall', pos: [-60, 0, -36], pos2: [60, 150, -36] }] }).includes('data-prop="wall"'));
assert.ok(M.svg(address, { props: [{ type: 'hole', pos: [80, 0, 82] }] }).includes('data-prop="hole"'));
// a field only one pose has (or a flag) does not turn into NaN mid-blend
const mixed = { poses: { keys: { a: address, c: { ...address, ty: -80, chestClub: true, noBall: true } }, timeline: [[0, 'a'], [1, 'c']] } };
for (const t of [0.25, 0.75]) { const s = M.build(M.poseAt(mixed, t)); assert.ok(s.C.every(Number.isFinite) && s.lH.every(Number.isFinite)); }
assert.strictEqual(M.poseAt(mixed, 0.75).noBall, true);
// a good move: lead arm straight, trail hand just below the lead hand on the grip, trail elbow points at the ground
const reach = BONES => BONES.upper + BONES.fore;
for (const p of [address, top]) {
  const s = M.build(p);
  assert.ok(dist(s.lS, s.lH) > 0.95 * reach(M.BONES), 'lead arm straight');
  assert.ok(dist(s.lH, s.tH) <= 8, 'trail hand on the grip next to the lead hand');
}
const st = M.build(top);
assert.ok(st.tE[1] < Math.min(st.tS[1], st.tH[1]) - 3, 'trail elbow below shoulder and hands at the top');
// address with club 'ball' still soles the club at the ball after the arm is straightened
close(dist(M.build(address).C, M.BALL), 0, 0.5);
// a folded lead arm on request (finish)
assert.ok(dist(M.build({ ...top, leadReach: 0.75 }).lS, M.build({ ...top, leadReach: 0.75 }).lH) < 0.8 * reach(M.BONES));
// aimAt soles the clubhead at any point (a chip's low point, a putt's follow-through)
close(dist(M.build({ ...address, aimAt: [40, 10, 80] }).C, [40, 10, 80]), 0, 0.5);
console.log('mannequin ok');
assert.ok(!M.svg(address, { view: 'face-on' }).includes('NaN') && !M.svg(top, { view: 'down-the-line' }).includes('NaN'), 'no NaN in the drawing');
