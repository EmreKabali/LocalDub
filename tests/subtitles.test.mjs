import assert from "node:assert/strict";
import test from "node:test";
import {captionPages} from "../remotion/captions.mjs";

test("long captions use two-line pages without losing words or timing", () => {
  const text = "Hello beautiful world this is a translated subtitle with several words.";
  const pages = captionPages([{start: 1, end: 9, text}], 10, 20, text => text.length);
  assert.ok(pages.length > 1);
  assert.ok(pages.every(page => page.lines.length <= 2));
  assert.equal(pages.flatMap(page => page.lines).join(" "), text);
  assert.equal(pages[0].start, 1);
  assert.equal(pages.at(-1).end, 9);
  for (let index = 1; index < pages.length; index++) {
    assert.equal(pages[index - 1].end, pages[index].start);
  }
});

test("captions respect gaps, overlapping cues, video end and Unicode text", () => {
  const pages = captionPages([
    {start: 0, end: 4, text: "Grüße aus Köln."},
    {start: 2, end: 3, text: "Ça va très bien."},
    {start: 5, end: 9, text: "¡Buenos días!"},
    {start: 10, end: 12, text: "Outside video."},
  ], 7, 100, text => text.length);
  assert.deepEqual(pages.map(page => [page.start, page.end]), [[0, 2], [2, 3], [5, 7]]);
  assert.equal(pages[1].lines[0], "Ça va très bien.");
});
