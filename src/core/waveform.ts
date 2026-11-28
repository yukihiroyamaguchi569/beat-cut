import type { Cut } from './cutTable'

/**
 * Height of the waveform in each of `buckets` equal slices of the song: the largest absolute
 * sample in the slice, across all channels. Slices with no samples (more slices than samples)
 * are 0. Channels are expected to be the same length; a shorter one only adds what it has.
 */
export function waveformPeaks(channels: readonly ArrayLike<number>[], buckets: number): number[] {
  if (!Number.isInteger(buckets) || buckets <= 0) return []
  const peaks = new Array<number>(buckets).fill(0)
  const length = Math.max(0, ...channels.map((channel) => channel.length))
  for (const channel of channels) {
    for (let i = 0; i < buckets; i++) {
      const end = Math.min(channel.length, Math.floor(((i + 1) * length) / buckets))
      let peak = peaks[i] ?? 0
      for (let j = Math.floor((i * length) / buckets); j < end; j++) {
        peak = Math.max(peak, Math.abs(channel[j] ?? 0))
      }
      peaks[i] = peak
    }
  }
  return peaks
}

/** Horizontal position of `time` on a strip `width` wide that spans the song, clamped to it. */
export function timeToX(time: number, duration: number, width: number): number {
  if (!isPositive(duration)) return 0
  return Math.min(width, Math.max(0, (time / duration) * width))
}

/** Song time at horizontal position `x` on a strip `width` wide, clamped to the song. */
export function xToTime(x: number, duration: number, width: number): number {
  if (!isPositive(width) || !isPositive(duration)) return 0
  return Math.min(duration, Math.max(0, (x / width) * duration))
}

/** True for a finite number above 0; false for NaN, which the length is before it is known. */
function isPositive(value: number): boolean {
  return Number.isFinite(value) && value > 0
}

/** Time each cut comes on screen: its first frame, the same boundary the preview and export use. */
export function cutStartTimes(cuts: readonly Pick<Cut, 'startFrame'>[], fps: number): number[] {
  return cuts.map((cut) => cut.startFrame / fps)
}
