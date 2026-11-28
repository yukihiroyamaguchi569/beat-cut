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
