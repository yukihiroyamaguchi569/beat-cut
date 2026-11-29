import type { Cut } from './cutTable'

/*
 * The sequence is the order the images are shown in: indices into the loaded images, one per
 * switch. The same index twice shows that image twice. Every function here returns a new
 * array and leaves its input alone; an index out of range gives back an unchanged copy.
 */

/** Every image once, in file-name order. */
export function initialSequence(imageCount: number): number[] {
  if (!Number.isInteger(imageCount) || imageCount <= 0) return []
  return Array.from({ length: imageCount }, (_, i) => i)
}

function inRange(sequence: readonly number[], index: number): boolean {
  return Number.isInteger(index) && index >= 0 && index < sequence.length
}

/** Move the item at `from` so that it ends up at position `to` (its index after the move). */
export function moveItem(sequence: readonly number[], from: number, to: number): number[] {
  const next = [...sequence]
  if (!inRange(sequence, from) || !inRange(sequence, to)) return next
  const [item] = next.splice(from, 1)
  if (item !== undefined) next.splice(to, 0, item)
  return next
}

/** Show the item at `index` once more, right after itself. */
export function duplicateItem(sequence: readonly number[], index: number): number[] {
  const next = [...sequence]
  const item = sequence[index]
  if (inRange(sequence, index) && item !== undefined) next.splice(index + 1, 0, item)
  return next
}

/** Take the item at `index` out of the order. */
export function removeItem(sequence: readonly number[], index: number): number[] {
  if (!inRange(sequence, index)) return [...sequence]
  return sequence.filter((_, i) => i !== index)
}

/** Show `image` (an index into the loaded images) last. */
export function appendItem(sequence: readonly number[], image: number): number[] {
  if (!Number.isInteger(image) || image < 0) return [...sequence]
  return [...sequence, image]
}

/** The images of `imageCount` that the sequence does not show at all, ascending. */
export function removedImages(sequence: readonly number[], imageCount: number): number[] {
  const shown = new Set(sequence)
  return initialSequence(imageCount).filter((image) => !shown.has(image))
}

/**
 * Cuts whose `imageIndex` (a position in the sequence) is replaced by the image shown there.
 * Throws for a position the sequence does not have, since the cuts were made from another one.
 */
export function resolveCuts(cuts: readonly Cut[], sequence: readonly number[]): Cut[] {
  return cuts.map((cut) => {
    const image = sequence[cut.imageIndex]
    if (image === undefined) {
      throw new Error(`cut position ${cut.imageIndex} is past the sequence (${sequence.length})`)
    }
    return { ...cut, imageIndex: image }
  })
}

/*
 * Dragging drops into a gap between items: gap g is just before item g, and gap
 * `sequence.length` is after the last one.
 */

/**
 * The `to` for moveItem when the item at `from` is dropped into `gap`. The item leaves its
 * old place first, so the gaps after it are one position earlier.
 */
export function positionForGap(from: number, gap: number): number {
  return gap > from ? gap - 1 : gap
}

/** The gap to draw the drop line in, or undefined when dropping there would not move the item. */
export function dropLineGap(from: number, gap: number): number | undefined {
  return gap === from || gap === from + 1 ? undefined : gap
}

/** Which positions of the sequence some cut shows; the rest have no switch to come on. */
export function usedPositions(
  cuts: readonly Pick<Cut, 'imageIndex'>[],
  sequenceLength: number,
): boolean[] {
  const used = new Set(cuts.map((cut) => cut.imageIndex))
  return Array.from({ length: Math.max(0, sequenceLength) }, (_, i) => used.has(i))
}

/** The position of the cut at `cutIndex` (the one on screen), or -1 when there is none. */
export function activePosition(cuts: readonly Pick<Cut, 'imageIndex'>[], cutIndex: number): number {
  return cuts[cutIndex]?.imageIndex ?? -1
}

/** Index in `cuts` of the cut that shows `position`, or -1 when no cut does. */
export function cutIndexOfPosition(
  cuts: readonly Pick<Cut, 'imageIndex'>[],
  position: number,
): number {
  return cuts.findIndex((cut) => cut.imageIndex === position)
}
