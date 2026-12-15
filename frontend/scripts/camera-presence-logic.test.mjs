import test from "node:test";
import assert from "node:assert/strict";
import {
  classifyFrameQuality,
  classifyTemporalChange,
  isPosePresent,
  isSpatiallyLowQuality,
  measureSpatialFrameQuality,
  measureTemporalDifference,
  summarizeSpatialQuality,
  measureFrameQuality,
  nextSampleInterval,
  NORMAL_SAMPLE_INTERVAL_MS,
  SUSPECT_SAMPLE_INTERVAL_MS,
} from "../src/components/candidate/cameraPresenceLogic.ts";

function rgbaFrame(width, height, pixelAt) {
  const data = new Uint8ClampedArray(width * height * 4);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const [r, g, b] = pixelAt(x, y);
      const offset = (y * width + x) * 4;
      data[offset] = r;
      data[offset + 1] = g;
      data[offset + 2] = b;
      data[offset + 3] = 255;
    }
  }
  return data;
}

test("classifies a very dark frame separately", () => {
  const pixels = rgbaFrame(8, 8, () => [5, 6, 5]);
  assert.equal(classifyFrameQuality(measureFrameQuality(pixels, 8, 8)), "DARK");
});

test("flags a bright but nearly uniform frame as low visual information", () => {
  const pixels = rgbaFrame(8, 8, () => [170, 170, 170]);
  assert.equal(classifyFrameQuality(measureFrameQuality(pixels, 8, 8)), "LOW_VISUAL_INFORMATION");
});

test("does not flag a high-detail frame as obscured", () => {
  const pixels = rgbaFrame(8, 8, (x, y) => ((x + y) % 2 ? [20, 20, 20] : [220, 220, 220]));
  assert.equal(classifyFrameQuality(measureFrameQuality(pixels, 8, 8)), "NORMAL");
});

test("rejects malformed or unavailable frame dimensions safely", () => {
  assert.equal(measureFrameQuality(new Uint8Array(4), 1, 1), null);
  assert.equal(classifyFrameQuality(null), "UNAVAILABLE");
});

test("pose fallback requires multiple visible landmarks", () => {
  assert.equal(isPosePresent([Array.from({ length: 5 }, () => ({ visibility: 0.6 }))]), true);
  assert.equal(isPosePresent([Array.from({ length: 4 }, () => ({ visibility: 0.9 }))]), false);
  assert.equal(isPosePresent([Array.from({ length: 8 }, () => ({ visibility: 0.1 }))]), false);
});

test("sampling is slower at baseline and faster while confirming a transition", () => {
  assert.equal(nextSampleInterval(0), NORMAL_SAMPLE_INTERVAL_MS);
  assert.equal(nextSampleInterval(1), SUSPECT_SAMPLE_INTERVAL_MS);
  assert.equal(nextSampleInterval(0), NORMAL_SAMPLE_INTERVAL_MS);
});


test("spatial metrics identify a single low-information region without labeling the whole frame", () => {
  const pixels = rgbaFrame(16, 12, (x, y) => (x < 4 && y < 4 ? [170, 170, 170] : ((x + y) % 2 ? [30, 30, 30] : [210, 210, 210])));
  const spatial = measureSpatialFrameQuality(pixels, 16, 12);
  assert.ok(spatial);
  assert.equal(spatial.tiles.length, 12);
  assert.equal(spatial.tiles[0].quality, "LOW_VISUAL_INFORMATION");
  assert.equal(spatial.tiles[1].quality, "NORMAL");
  const distribution = summarizeSpatialQuality(spatial);
  assert.ok(distribution);
  assert.equal(distribution.lowInformationTileRatio, 1 / 12);
  assert.equal(distribution.normalTileRatio, 11 / 12);
});

test("spatial analysis reports a uniformly dark frame across all tiles", () => {
  const pixels = rgbaFrame(16, 12, () => [8, 8, 8]);
  const spatial = measureSpatialFrameQuality(pixels, 16, 12);
  assert.ok(spatial);
  assert.ok(spatial.tiles.every((tile) => tile.quality === "DARK"));
  assert.equal(summarizeSpatialQuality(spatial)?.darkTileRatio, 1);
});

test("spatial warning threshold requires at least 9 of 12 low-quality tiles", () => {
  assert.equal(isSpatiallyLowQuality({
    darkTileRatio: 0,
    lowInformationTileRatio: 8 / 12,
    normalTileRatio: 4 / 12,
  }), false);
  assert.equal(isSpatiallyLowQuality({
    darkTileRatio: 0,
    lowInformationTileRatio: 9 / 12,
    normalTileRatio: 3 / 12,
  }), true);
  assert.equal(isSpatiallyLowQuality(null), false);
});

test("spatial warning can coexist with normal global frame quality", () => {
  const pixels = rgbaFrame(32, 24, (x, y) => {
    const column = Math.floor(x / 8);
    const row = Math.floor(y / 8);
    const tileIndex = row * 4 + column;
    if (tileIndex < 9) {
      const level = 80 + tileIndex * 7;
      return [level, level, level];
    }
    return ((x + y) % 2 ? [40, 40, 40] : [220, 220, 220]);
  });
  assert.equal(classifyFrameQuality(measureFrameQuality(pixels, 32, 24)), "NORMAL");
  const distribution = summarizeSpatialQuality(measureSpatialFrameQuality(pixels, 32, 24));
  assert.ok(distribution);
  assert.equal(distribution.lowInformationTileRatio, 0.75);
  assert.equal(isSpatiallyLowQuality(distribution), true);
});

test("temporal analysis reports no change for identical frames", () => {
  const frame = rgbaFrame(16, 12, (x, y) => ((x + y) % 2 ? [30, 30, 30] : [210, 210, 210]));
  const metrics = measureTemporalDifference(frame, frame, 16, 12);
  assert.ok(metrics);
  assert.equal(metrics.meanAbsoluteDifference, 0);
  assert.equal(metrics.changedPixelRatio, 0);
  assert.equal(metrics.changedTileRatio, 0);
  assert.equal(classifyTemporalChange(metrics), "MINOR_CHANGE");
});

test("temporal analysis distinguishes a regional change from a widespread change", () => {
  const previous = rgbaFrame(16, 12, () => [40, 40, 40]);
  const regional = rgbaFrame(16, 12, (x, y) => (x < 8 && y < 6 ? [220, 220, 220] : [40, 40, 40]));
  const regionalMetrics = measureTemporalDifference(regional, previous, 16, 12);
  assert.ok(regionalMetrics);
  assert.equal(classifyTemporalChange(regionalMetrics), "REGIONAL_CHANGE");
  assert.ok(regionalMetrics.changedTileRatio < 0.5);

  const widespread = rgbaFrame(16, 12, (x, y) => ((x + y) % 2 ? [220, 220, 220] : [40, 40, 40]));
  const widespreadMetrics = measureTemporalDifference(widespread, previous, 16, 12);
  assert.ok(widespreadMetrics);
  assert.equal(classifyTemporalChange(widespreadMetrics), "WIDESPREAD_CHANGE");
});

test("spatial and temporal analysis reject invalid buffers and grid sizes", () => {
  const frame = rgbaFrame(8, 8, () => [100, 100, 100]);
  assert.equal(measureSpatialFrameQuality(frame, 8, 8, 0, 2), null);
  assert.equal(measureSpatialFrameQuality(new Uint8Array(4), 8, 8), null);
  assert.equal(measureTemporalDifference(frame, new Uint8Array(4), 8, 8), null);
  assert.equal(classifyTemporalChange(null), "INSUFFICIENT_DATA");
  assert.equal(summarizeSpatialQuality(null), null);
});
