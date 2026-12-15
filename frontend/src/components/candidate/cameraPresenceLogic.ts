export type FrameQuality = "NORMAL" | "DARK" | "LOW_VISUAL_INFORMATION" | "UNAVAILABLE";
export type PresenceCandidate = "PERSON" | "NO_PERSON" | "LOW_IMAGE_QUALITY";

export type FrameMetrics = {
  brightnessMean: number;
  luminanceVariance: number;
  edgeDensity: number;
};

export type SpatialTileMetrics = FrameMetrics & {
  column: number;
  row: number;
  quality: Exclude<FrameQuality, "UNAVAILABLE">;
};

export type SpatialFrameMetrics = {
  columns: number;
  rows: number;
  tiles: SpatialTileMetrics[];
};

export type TemporalDifferenceMetrics = {
  meanAbsoluteDifference: number;
  changedPixelRatio: number;
  changedTileRatio: number;
};

export type TemporalChange = "INSUFFICIENT_DATA" | "MINOR_CHANGE" | "REGIONAL_CHANGE" | "WIDESPREAD_CHANGE";

export type SpatialQualityDistribution = {
  darkTileRatio: number;
  lowInformationTileRatio: number;
  normalTileRatio: number;
};

// Experimental threshold: at least 9 of 12 tiles must have low visual quality.
// This is an image-quality warning only, not evidence that the lens is covered.
export const SPATIAL_LOW_QUALITY_TILE_RATIO_THRESHOLD = 0.75;

export function isSpatiallyLowQuality(
  distribution: SpatialQualityDistribution | null
): boolean {
  if (!distribution) return false;
  return distribution.darkTileRatio + distribution.lowInformationTileRatio
    >= SPATIAL_LOW_QUALITY_TILE_RATIO_THRESHOLD;
}

export const NORMAL_SAMPLE_INTERVAL_MS = 2500;
export const SUSPECT_SAMPLE_INTERVAL_MS = 1000;
export const PERSISTENT_SAMPLE_COUNT = 3;
export const DARK_FRAME_THRESHOLD = 22;
const LOW_VARIANCE_THRESHOLD = 7;
const LOW_EDGE_DENSITY_THRESHOLD = 0.02;
const EDGE_DIFFERENCE_THRESHOLD = 18;
const TEMPORAL_PIXEL_DIFFERENCE_THRESHOLD = 18;
const MINOR_CHANGE_RATIO = 0.08;
const WIDESPREAD_PIXEL_CHANGE_RATIO = 0.25;
const WIDESPREAD_TILE_CHANGE_RATIO = 0.5;
const CHANGED_TILE_LOCAL_RATIO = 0.25;

/** Computes lightweight image-quality metrics from an RGBA pixel buffer. */
export function measureFrameQuality(
  pixels: ArrayLike<number>,
  width: number,
  height: number
): FrameMetrics | null {
  if (width < 2 || height < 2 || pixels.length < width * height * 4) return null;

  const luminance = new Float32Array(width * height);
  let total = 0;
  for (let i = 0; i < width * height; i += 1) {
    const offset = i * 4;
    const value = 0.2126 * pixels[offset] + 0.7152 * pixels[offset + 1] + 0.0722 * pixels[offset + 2];
    luminance[i] = value;
    total += value;
  }
  return measureLuminanceRegion(luminance, width, 0, width, 0, height, total / luminance.length);
}

function measureLuminanceRegion(
  luminance: Float32Array,
  frameWidth: number,
  left: number,
  right: number,
  top: number,
  bottom: number,
  frameMean?: number
): FrameMetrics {
  const count = (right - left) * (bottom - top);
  let total = 0;
  if (frameMean === undefined) {
    for (let y = top; y < bottom; y += 1) {
      for (let x = left; x < right; x += 1) total += luminance[y * frameWidth + x];
    }
  } else {
    total = frameMean * count;
  }
  const mean = total / count;
  let squaredDifference = 0;
  let edgeCount = 0;
  let edgeComparisons = 0;
  for (let y = top; y < bottom; y += 1) {
    for (let x = left; x < right; x += 1) {
      const index = y * frameWidth + x;
      const delta = luminance[index] - mean;
      squaredDifference += delta * delta;
      if (x + 1 < right) {
        edgeComparisons += 1;
        if (Math.abs(luminance[index] - luminance[index + 1]) >= EDGE_DIFFERENCE_THRESHOLD) edgeCount += 1;
      }
      if (y + 1 < bottom) {
        edgeComparisons += 1;
        if (Math.abs(luminance[index] - luminance[index + frameWidth]) >= EDGE_DIFFERENCE_THRESHOLD) edgeCount += 1;
      }
    }
  }
  return {
    brightnessMean: mean,
    luminanceVariance: squaredDifference / count,
    edgeDensity: edgeComparisons ? edgeCount / edgeComparisons : 0,
  };
}

function toLuminance(pixels: ArrayLike<number>, pixelCount: number): Float32Array {
  const luminance = new Float32Array(pixelCount);
  for (let i = 0; i < pixelCount; i += 1) {
    const offset = i * 4;
    luminance[i] = 0.2126 * pixels[offset] + 0.7152 * pixels[offset + 1] + 0.0722 * pixels[offset + 2];
  }
  return luminance;
}

/**
 * Measures image quality per tile. Tile results are evidence about the image,
 * not proof of lens obstruction; plain walls and static scenes can look similar.
 */
export function measureSpatialFrameQuality(
  pixels: ArrayLike<number>,
  width: number,
  height: number,
  columns = 4,
  rows = 3
): SpatialFrameMetrics | null {
  if (
    width < 2 || height < 2 ||
    pixels.length < width * height * 4 ||
    !Number.isInteger(columns) || !Number.isInteger(rows) ||
    columns < 1 || rows < 1 || columns > width || rows > height
  ) return null;

  const luminance = toLuminance(pixels, width * height);
  const tiles: SpatialTileMetrics[] = [];
  for (let row = 0; row < rows; row += 1) {
    const top = Math.floor((row * height) / rows);
    const bottom = Math.floor(((row + 1) * height) / rows);
    for (let column = 0; column < columns; column += 1) {
      const left = Math.floor((column * width) / columns);
      const right = Math.floor(((column + 1) * width) / columns);
      const metrics = measureLuminanceRegion(luminance, width, left, right, top, bottom);
      tiles.push({ column, row, ...metrics, quality: classifyFrameQuality(metrics) as SpatialTileMetrics["quality"] });
    }
  }
  return { columns, rows, tiles };
}

/** Summarizes how quality labels are distributed across spatial tiles. */
export function summarizeSpatialQuality(
  spatial: SpatialFrameMetrics | null
): SpatialQualityDistribution | null {
  if (!spatial || spatial.tiles.length === 0) return null;
  const total = spatial.tiles.length;
  const dark = spatial.tiles.filter((tile) => tile.quality === "DARK").length;
  const lowInformation = spatial.tiles.filter((tile) => tile.quality === "LOW_VISUAL_INFORMATION").length;
  const normal = spatial.tiles.filter((tile) => tile.quality === "NORMAL").length;
  return {
    darkTileRatio: dark / total,
    lowInformationTileRatio: lowInformation / total,
    normalTileRatio: normal / total,
  };
}

/**
 * Compares two same-sized RGBA frames. The output describes visual change only;
 * it cannot identify the cause (lens cover, lighting, movement, or scene change).
 */
export function measureTemporalDifference(
  currentPixels: ArrayLike<number>,
  previousPixels: ArrayLike<number>,
  width: number,
  height: number,
  columns = 4,
  rows = 3
): TemporalDifferenceMetrics | null {
  const pixelCount = width * height;
  if (
    width < 2 || height < 2 ||
    currentPixels.length < pixelCount * 4 ||
    previousPixels.length < pixelCount * 4 ||
    !Number.isInteger(columns) || !Number.isInteger(rows) ||
    columns < 1 || rows < 1 || columns > width || rows > height
  ) return null;

  const current = toLuminance(currentPixels, pixelCount);
  const previous = toLuminance(previousPixels, pixelCount);
  let totalDifference = 0;
  let changedPixels = 0;
  let changedTiles = 0;

  for (let row = 0; row < rows; row += 1) {
    const top = Math.floor((row * height) / rows);
    const bottom = Math.floor(((row + 1) * height) / rows);
    for (let column = 0; column < columns; column += 1) {
      const left = Math.floor((column * width) / columns);
      const right = Math.floor(((column + 1) * width) / columns);
      let tileChanged = 0;
      let tilePixels = 0;
      for (let y = top; y < bottom; y += 1) {
        for (let x = left; x < right; x += 1) {
          const index = y * width + x;
          const difference = Math.abs(current[index] - previous[index]);
          totalDifference += difference;
          tilePixels += 1;
          if (difference >= TEMPORAL_PIXEL_DIFFERENCE_THRESHOLD) {
            changedPixels += 1;
            tileChanged += 1;
          }
        }
      }
      if (tilePixels > 0 && tileChanged / tilePixels >= CHANGED_TILE_LOCAL_RATIO) changedTiles += 1;
    }
  }

  return {
    meanAbsoluteDifference: totalDifference / pixelCount,
    changedPixelRatio: changedPixels / pixelCount,
    changedTileRatio: changedTiles / (columns * rows),
  };
}

/** Converts temporal metrics into a coarse change label, never an obstruction verdict. */
export function classifyTemporalChange(metrics: TemporalDifferenceMetrics | null): TemporalChange {
  if (!metrics) return "INSUFFICIENT_DATA";
  if (metrics.changedPixelRatio < MINOR_CHANGE_RATIO) return "MINOR_CHANGE";
  if (
    metrics.changedPixelRatio >= WIDESPREAD_PIXEL_CHANGE_RATIO &&
    metrics.changedTileRatio >= WIDESPREAD_TILE_CHANGE_RATIO
  ) return "WIDESPREAD_CHANGE";
  return "REGIONAL_CHANGE";
}

/**
 * This deliberately reports a low-information image as a suspicion, not proof
 * that a lens was covered. A plain wall or a static scene can look similar.
 */
export function classifyFrameQuality(metrics: FrameMetrics | null): FrameQuality {
  if (!metrics) return "UNAVAILABLE";
  if (metrics.brightnessMean < DARK_FRAME_THRESHOLD) return "DARK";
  if (
    metrics.luminanceVariance < LOW_VARIANCE_THRESHOLD &&
    metrics.edgeDensity < LOW_EDGE_DENSITY_THRESHOLD
  ) {
    return "LOW_VISUAL_INFORMATION";
  }
  return "NORMAL";
}

export function isPosePresent(
  poses: Array<Array<{ visibility?: number; presence?: number }>>
): boolean {
  return poses.some((landmarks) => {
    const visibleLandmarks = landmarks.filter((point) =>
      (point.visibility ?? point.presence ?? 0) >= 0.35
    ).length;
    return visibleLandmarks >= 5;
  });
}

export function nextSampleInterval(candidateSamples: number): number {
  return candidateSamples > 0
    ? SUSPECT_SAMPLE_INTERVAL_MS
    : NORMAL_SAMPLE_INTERVAL_MS;
}
