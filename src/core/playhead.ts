import type { Cut } from './cutTable'

/**
 * Index of the cut on screen at `time` (seconds), or -1 before the first cut.
 * A cut starts at `startFrame / fps`, the same boundary the export uses.
 * After the last cut ends the last cut stays on screen, like a video's last frame.
 * Cuts must be ascending by startFrame; this is a binary search, so it is cheap every frame.
 */
export function cutIndexAt(
  cuts: readonly Pick<Cut, 'startFrame'>[],
  time: number,
  fps: number,
): number {
  // Find how many cuts have started by `time`.
  let low = 0
  let high = cuts.length
  while (low < high) {
    const mid = Math.floor((low + high) / 2)
    const cut = cuts[mid]
    if (cut !== undefined && cut.startFrame / fps <= time) low = mid + 1
    else high = mid
  }
  return low - 1
}

/**
 * Where to seek to show the cut from its first frame. Browsers keep media time in whole
 * microseconds and truncate (Chrome reads 17.1666666… back as 17.166666), which would land
 * just before the boundary and show the previous cut, so aim 2 microseconds past it.
 */
export function cutSeekTime(cut: Pick<Cut, 'startFrame'>, fps: number): number {
  return cut.startFrame / fps + 2e-6
}

/**
 * Frame number shown at `time` (seconds): the last frame f with f / fps <= time.
 * `time * fps` alone can land just below an integer, so it is corrected against
 * the same comparison cutIndexAt uses.
 */
export function frameAt(time: number, fps: number): number {
  const frame = Math.floor(time * fps)
  if ((frame + 1) / fps <= time) return frame + 1
  return frame / fps > time ? frame - 1 : frame
}

/** Frame number shown at `time`, held at the last frame of the table once the song ends. */
export function playheadFrame(
  cuts: readonly Pick<Cut, 'startFrame' | 'frameCount'>[],
  time: number,
  fps: number,
): number {
  const frame = frameAt(time, fps)
  const last = cuts[cuts.length - 1]
  return last ? Math.min(frame, last.startFrame + last.frameCount - 1) : frame
}

/** Seconds with 2 decimals, e.g. 18.00. */
export function formatClock(seconds: number): string {
  return seconds.toFixed(2)
}

export interface ScrollView {
  scrollTop: number
  height: number
  /** Height covered at the top of the view, e.g. by a sticky header. */
  topInset: number
}

export interface RowBox {
  /** Row top, measured from the top of the scrolled content. */
  top: number
  height: number
}

/** The scrollTop that brings the row fully into view, moving as little as possible. */
export function revealScrollTop(view: ScrollView, row: RowBox): number {
  const visibleTop = view.scrollTop + view.topInset
  if (row.top < visibleTop) return Math.max(0, row.top - view.topInset)
  const overflow = row.top + row.height - (view.scrollTop + view.height)
  return overflow > 0 ? view.scrollTop + overflow : view.scrollTop
}

/**
 * Message for a failed audio.play(), or undefined when the play request was only cut short
 * by a pause or by loading another song, which is not an error the user needs to see.
 */
export function playErrorMessage(error: unknown): string | undefined {
  if (error instanceof DOMException && error.name === 'AbortError') return undefined
  return error instanceof Error ? error.message : String(error)
}
