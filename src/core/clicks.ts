/** Which beats get a click while the song plays. */
export type ClickMode = 'off' | 'every' | 'alternate'

/** Beats that get a click: none, all, or every other one starting from the first. */
export function clickBeats(beats: readonly number[], mode: ClickMode): number[] {
  if (mode === 'off') return []
  if (mode === 'every') return [...beats]
  return beats.filter((_, i) => i % 2 === 0)
}

/** Beats with from <= beat < to. `beats` must be ascending; this is a binary search. */
export function beatsInRange(beats: readonly number[], from: number, to: number): number[] {
  let low = 0
  let high = beats.length
  while (low < high) {
    const mid = Math.floor((low + high) / 2)
    const beat = beats[mid]
    if (beat !== undefined && beat < from) low = mid + 1
    else high = mid
  }
  const found: number[] = []
  for (let i = low; i < beats.length; i++) {
    const beat = beats[i]
    if (beat === undefined || beat >= to) break
    found.push(beat)
  }
  return found
}

/**
 * How far behind the scheduled edge the play position may read and still count as the same
 * run (seconds). The position can wobble back slightly between reads; a bigger step back is a seek.
 */
const BACKWARD_TOLERANCE = 0.05

export interface DueClicks {
  /** Beats (song seconds) to schedule now. */
  beats: number[]
  /** Song time up to which clicks are now scheduled; pass it back on the next call. */
  until: number
}

/**
 * Beats to schedule on this tick of a look-ahead scheduler: those from where the last tick
 * stopped (`scheduledUntil`) up to `songNow + lookahead`. Each beat comes out once across ticks.
 * Without a previous tick, or when the position jumped (forward past the scheduled edge, or
 * back by more than a wobble), it starts again from `songNow`, so beats already behind are skipped.
 */
export function dueClicks(
  beats: readonly number[],
  scheduledUntil: number | undefined,
  songNow: number,
  lookahead: number,
): DueClicks {
  const to = songNow + lookahead
  const resume =
    scheduledUntil !== undefined &&
    scheduledUntil >= songNow &&
    scheduledUntil <= to + BACKWARD_TOLERANCE
  const from = resume ? scheduledUntil : songNow
  return { beats: beatsInRange(beats, from, to), until: Math.max(from, to) }
}

/** The song position and a steady wall clock, read at one moment (seconds). */
export interface ClockReading {
  song: number
  wall: number
}

/**
 * Whether the song moved forward by as much as the wall clock between two readings, within
 * `tolerance` seconds. Right after play or a seek the song position stands still, jumps and
 * stalls for a moment before it runs steadily, and only then does it tell where the song is.
 */
export function songInStep(prev: ClockReading, now: ClockReading, tolerance: number): boolean {
  const songStep = now.song - prev.song
  return songStep > 0 && Math.abs(songStep - (now.wall - prev.wall)) <= tolerance
}

/** The latency figures an AudioContext reports (seconds); a browser may lack either. */
export interface OutputLatency {
  readonly baseLatency?: number
  readonly outputLatency?: number
}

/**
 * Seconds from the context clock (`currentTime`) until a sample is heard: `baseLatency` (graph to
 * the audio subsystem) plus `outputLatency` (subsystem to the device). A missing, non-finite or
 * negative figure counts as 0.
 */
export function outputDelay(latency: OutputLatency): number {
  return latencyOrZero(latency.baseLatency) + latencyOrZero(latency.outputLatency)
}

export interface BookingDelay {
  /** Output delay to time new clicks with (seconds). */
  delay: number
  /** Whether it moved off the one booked clicks were timed with, so those sound off the beat. */
  moved: boolean
}

/**
 * The output delay to time clicks with: the one already booked clicks were timed with (`booked`)
 * while `now` stays within `tolerance` of it, so small wobbles do not shift the clicks; otherwise
 * `now`, and `moved` tells whether clicks booked with the old one need dropping.
 */
export function bookingDelay(
  booked: number | undefined,
  now: number,
  tolerance: number,
): BookingDelay {
  if (booked !== undefined && Math.abs(now - booked) <= tolerance) {
    return { delay: booked, moved: false }
  }
  return { delay: now, moved: booked !== undefined }
}

function latencyOrZero(value: number | undefined): number {
  return value !== undefined && Number.isFinite(value) && value > 0 ? value : 0
}

/**
 * AudioContext time at which to book song time `songTime` so it is heard with the song, given both
 * clocks read at one moment and the context's output delay. The song position is taken as what is
 * heard now; a sample booked on the context is heard `delay` after its booked time.
 */
export function songToContextTime(
  songTime: number,
  songNow: number,
  contextNow: number,
  delay: number,
): number {
  return contextNow + (songTime - songNow) - delay
}
