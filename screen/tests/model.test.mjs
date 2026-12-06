import { test } from "node:test";
import assert from "node:assert/strict";
import { mergeSegments, holdingText, sparkHeights, formatClock, formatReal, pendingSeconds } from "../model.mjs";
import { controllerSvg } from "../controller.mjs";

test("merge", () => assert.deepEqual(mergeSegments([...Array(6)].map(() => ["down","MP"]).concat([...Array(6)].map(() => ["down","HP"]))).map(s => [s.start, s.length, s.label]), [[0,6,"↓ + MEDIUM PUNCH"],[6,6,"↓ + HEAVY PUNCH"]]));
test("idle", () => assert.equal(mergeSegments(Array(12).fill([]))[0].label, "nothing"));
test("holding", () => { assert.equal(holdingText(["down","MP"]), "↓ + MEDIUM PUNCH"); assert.equal(holdingText([]), "(nothing)"); assert.equal(holdingText(["LP"]), "LIGHT PUNCH"); });
test("spark cap", () => assert.deepEqual(sparkHeights([3, 6, 12]), [0.5, 1, 1]));
test("clocks", () => { assert.equal(formatClock(1.1), "0:01.1"); assert.equal(formatReal(33), "0:33"); assert.equal(formatReal(3725), "1:02:05"); });
test("controller lights", () => { const s = controllerSvg("#ff8a2a", ["down","MP"]); assert.match(s, /data-btn="down"[^>]*fill="#ff8a2a"/); assert.match(s, /data-btn="X"[^>]*fill="#ff8a2a"/); assert.doesNotMatch(s, /data-btn="B"[^>]*fill="#ff8a2a"/); });

test("merge keeps button order and labels walks", () => {
  const segs = mergeSegments([["left"], ["left"], ["MP", "down"], ["down", "MP"], []]);
  assert.deepEqual(segs.map(s => [s.start, s.length, s.label]), [[0, 2, "← walk"], [2, 2, "↓ + MEDIUM PUNCH"], [4, 1, "nothing"]]);
  assert.deepEqual(segs[1].buttons, ["down", "MP"]);
});
test("merge of an empty plan", () => assert.deepEqual(mergeSegments([]), []));
test("holding orders like the pad", () => assert.equal(holdingText(["HP", "down"]), "↓ + HEAVY PUNCH"));
test("spark custom cap", () => assert.deepEqual(sparkHeights([1, 0, -1], 2), [0.5, 0, 0]));
test("clock rounding", () => { assert.equal(formatClock(0), "0:00.0"); assert.equal(formatClock(61.25), "1:01.2"); assert.equal(formatReal(0), "0:00"); assert.equal(formatReal(59.9), "0:59"); });
test("pending seconds", () => { assert.equal(pendingSeconds(1000, 4200), 3.2); assert.equal(pendingSeconds(5000, 4000), 0); });
test("controller face buttons", () => {
  const s = controllerSvg("#4ea8ff", ["LP", "up", "HK"]);
  for (const b of ["Y", "up", "R"]) assert.match(s, new RegExp(`data-btn="${b}"[^>]*fill="#4ea8ff"`));
  for (const b of ["A", "B", "X", "L", "down", "left", "right"]) assert.doesNotMatch(s, new RegExp(`data-btn="${b}"[^>]*fill="#4ea8ff"`));
  assert.match(s, /data-btn="Y"[^>]*class="btn on"/);
  for (const t of ["L · HP", "R · HK", ">MP<", ">MK<", ">LK<", ">LP<"]) assert.ok(s.includes(t), t);
});

// Every attack must light exactly its physical SNES button, including both shoulders.
test("all six attacks", () => {
  for (const [game, physical] of Object.entries({LP:"Y",MP:"X",HP:"L",LK:"B",MK:"A",HK:"R"})) {
    const s = controllerSvg("#ffffff", [game]);
    assert.equal((s.match(/class="btn on"/g) || []).length, 1);
    assert.match(s, new RegExp(`data-btn="${physical}"[^>]*class="btn on"`));
  }
});
