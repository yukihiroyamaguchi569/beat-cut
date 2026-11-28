/**
 * How one beat looks on the timeline:
 * - `empty`: before the first image, nothing on screen
 * - `switch`: the image `image` (0-based) starts here
 * - `hold`: the image that started earlier is still on screen
 * - `unused`: a switch past the last image, so it changes nothing; `held` tells whether
 *   the last image is still on screen there (false only when there are no images)
 */
export type BeatCell =
  | { kind: 'empty' }
  | { kind: 'switch'; image: number }
  | { kind: 'hold' }
  | { kind: 'unused'; held: boolean }

/**
 * The look of each of `beatCount` beats. `switches` are ascending beat indices; only the
 * first `imageCount` of them switch, and the last image stays until the end.
 */
export function beatCells(
  beatCount: number,
  switches: readonly number[],
  imageCount: number,
): BeatCell[] {
  const cells: BeatCell[] = Array.from({ length: beatCount }, () => ({ kind: 'empty' }))
  const switchAt = new Map(switches.map((beat, i) => [beat, i]))
  let showing = false
  cells.forEach((_, beat) => {
    const order = switchAt.get(beat)
    if (order !== undefined && order < imageCount) {
      cells[beat] = { kind: 'switch', image: order }
      showing = true
    } else if (order !== undefined) {
      cells[beat] = { kind: 'unused', held: showing }
    } else if (showing) {
      cells[beat] = { kind: 'hold' }
    }
  })
  return cells
}

/**
 * Whether the light band of the image on screen reaches this cell from the beat before,
 * so the gap to the cell on its left is filled in.
 */
export function continuesBand(cell: BeatCell): boolean {
  return cell.kind === 'hold' || (cell.kind === 'unused' && cell.held)
}

/**
 * The beats a switch may go on: those before the song ends. A beat at the very end
 * (the server allows one) would show its image for no frames, so the cut table rejects it.
 */
export function beatsBeforeEnd(beats: readonly number[], duration: number): number[] {
  return beats.filter((beat) => beat < duration)
}

/** Images that some switch brings on screen. */
export function usedImageCount(switchCount: number, imageCount: number): number {
  return Math.min(switchCount, imageCount)
}

/** Switches past the last image, which change nothing. */
export function unusedSwitchCount(switchCount: number, imageCount: number): number {
  return Math.max(0, switchCount - imageCount)
}

/** "01", "02", … for the 0-based image index. */
export function imageLabel(image: number): string {
  return String(image + 1).padStart(2, '0')
}
