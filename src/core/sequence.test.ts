import { describe, expect, it } from 'vitest'
import type { Cut } from './cutTable'
import { buildExportRequest } from './exportPlan'
import {
  activePosition,
  appendItem,
  cutIndexOfPosition,
  dropLineGap,
  duplicateItem,
  initialSequence,
  moveItem,
  positionForGap,
  removedImages,
  removeItem,
  resolveCuts,
  usedPositions,
} from './sequence'

function cut(imageIndex: number, startFrame: number, frameCount: number): Cut {
  return { imageIndex, startFrame, frameCount }
}

/** Run `fn` on a frozen copy, so any change to the input throws. */
function untouched<T>(sequence: number[], fn: (s: readonly number[]) => T): T {
  const frozen = Object.freeze([...sequence])
  const result = fn(frozen)
  expect(frozen).toEqual(sequence)
  expect(result).not.toBe(frozen)
  return result
}

describe('initialSequence', () => {
  it('lists every image once in order', () => {
    expect(initialSequence(4)).toEqual([0, 1, 2, 3])
  })

  it('has one item for one image', () => {
    expect(initialSequence(1)).toEqual([0])
  })

  it('is empty for no images or a count that is not a non-negative integer', () => {
    expect(initialSequence(0)).toEqual([])
    expect(initialSequence(-2)).toEqual([])
    expect(initialSequence(2.5)).toEqual([])
    expect(initialSequence(Number.NaN)).toEqual([])
  })
})

describe('moveItem', () => {
  it('puts the item at `to`, moving it later', () => {
    expect(untouched([0, 1, 2, 3], (s) => moveItem(s, 0, 2))).toEqual([1, 2, 0, 3])
  })

  it('puts the item at `to`, moving it earlier', () => {
    expect(untouched([0, 1, 2, 3], (s) => moveItem(s, 3, 1))).toEqual([0, 3, 1, 2])
  })

  it('moves to the first and the last position', () => {
    expect(moveItem([0, 1, 2], 2, 0)).toEqual([2, 0, 1])
    expect(moveItem([0, 1, 2], 0, 2)).toEqual([1, 2, 0])
  })

  it('keeps the order when `from` and `to` are the same', () => {
    expect(untouched([4, 5], (s) => moveItem(s, 1, 1))).toEqual([4, 5])
  })

  it('moves one of two copies of the same image', () => {
    expect(moveItem([7, 7, 2], 1, 2)).toEqual([7, 2, 7])
  })

  it('returns an unchanged copy for an index out of range', () => {
    expect(untouched([0, 1, 2], (s) => moveItem(s, 3, 0))).toEqual([0, 1, 2])
    expect(untouched([0, 1, 2], (s) => moveItem(s, 0, 3))).toEqual([0, 1, 2])
    expect(untouched([0, 1, 2], (s) => moveItem(s, -1, 0))).toEqual([0, 1, 2])
    expect(untouched([0, 1, 2], (s) => moveItem(s, 0.5, 1))).toEqual([0, 1, 2])
    expect(untouched([], (s) => moveItem(s, 0, 0))).toEqual([])
  })
})

describe('duplicateItem', () => {
  it('inserts the copy right after the item', () => {
    expect(untouched([0, 1, 2], (s) => duplicateItem(s, 1))).toEqual([0, 1, 1, 2])
  })

  it('duplicates the first and the last item', () => {
    expect(duplicateItem([0, 1, 2], 0)).toEqual([0, 0, 1, 2])
    expect(duplicateItem([0, 1, 2], 2)).toEqual([0, 1, 2, 2])
  })

  it('duplicates the only item', () => {
    expect(duplicateItem([5], 0)).toEqual([5, 5])
  })

  it('returns an unchanged copy for an index out of range', () => {
    expect(untouched([0, 1], (s) => duplicateItem(s, 2))).toEqual([0, 1])
    expect(untouched([0, 1], (s) => duplicateItem(s, -1))).toEqual([0, 1])
    expect(untouched([0, 1], (s) => duplicateItem(s, 1.5))).toEqual([0, 1])
    expect(untouched([], (s) => duplicateItem(s, 0))).toEqual([])
  })
})

describe('removeItem', () => {
  it('takes out only the item at the index', () => {
    expect(untouched([0, 1, 2], (s) => removeItem(s, 1))).toEqual([0, 2])
  })

  it('takes out one copy and keeps the other', () => {
    expect(removeItem([3, 3, 4], 0)).toEqual([3, 4])
  })

  it('removes the first, the last and the only item', () => {
    expect(removeItem([0, 1, 2], 0)).toEqual([1, 2])
    expect(removeItem([0, 1, 2], 2)).toEqual([0, 1])
    expect(removeItem([9], 0)).toEqual([])
  })

  it('returns an unchanged copy for an index out of range', () => {
    expect(untouched([0, 1], (s) => removeItem(s, 2))).toEqual([0, 1])
    expect(untouched([0, 1], (s) => removeItem(s, -1))).toEqual([0, 1])
    expect(untouched([0, 1], (s) => removeItem(s, 0.5))).toEqual([0, 1])
  })
})

describe('appendItem', () => {
  it('adds the image at the end', () => {
    expect(untouched([2, 0], (s) => appendItem(s, 1))).toEqual([2, 0, 1])
  })

  it('adds to an empty sequence', () => {
    expect(appendItem([], 0)).toEqual([0])
  })

  it('adds an image that is already shown once more', () => {
    expect(appendItem([1], 1)).toEqual([1, 1])
  })

  it('returns an unchanged copy for an image that is not a non-negative integer', () => {
    expect(untouched([0], (s) => appendItem(s, -1))).toEqual([0])
    expect(untouched([0], (s) => appendItem(s, 1.5))).toEqual([0])
    expect(untouched([0], (s) => appendItem(s, Number.NaN))).toEqual([0])
  })
})

describe('removedImages', () => {
  it('lists the images not shown at all, ascending', () => {
    expect(untouched([4, 1, 1], (s) => removedImages(s, 5))).toEqual([0, 2, 3])
  })

  it('is empty when every image is shown', () => {
    expect(removedImages([2, 0, 1], 3)).toEqual([])
  })

  it('lists every image for an empty sequence', () => {
    expect(removedImages([], 3)).toEqual([0, 1, 2])
  })

  it('is empty when there are no images', () => {
    expect(removedImages([], 0)).toEqual([])
  })

  it('ignores items past the image count', () => {
    expect(removedImages([0, 7], 2)).toEqual([1])
  })
})

describe('resolveCuts', () => {
  it('replaces each position with the image shown there and keeps the frames', () => {
    const cuts = [cut(0, 0, 10), cut(1, 10, 5), cut(2, 15, 8)]
    expect(resolveCuts(cuts, [2, 0, 2])).toEqual([cut(2, 0, 10), cut(0, 10, 5), cut(2, 15, 8)])
    expect(cuts[0]?.imageIndex).toBe(0)
  })

  it('resolves cuts that skip a position', () => {
    // Position 1 rounded to 0 frames and has no cut.
    expect(resolveCuts([cut(0, 0, 4), cut(2, 4, 4)], [5, 6, 7])).toEqual([
      cut(5, 0, 4),
      cut(7, 4, 4),
    ])
  })

  it('returns nothing for no cuts', () => {
    expect(resolveCuts([], [0, 1])).toEqual([])
  })

  it('throws for a position past the sequence', () => {
    expect(() => resolveCuts([cut(0, 0, 1), cut(2, 1, 1)], [0, 1])).toThrow(
      'cut position 2 is past the sequence (2)',
    )
  })

  it('exports one image shown twice as one upload used by two cuts', () => {
    const sequence = duplicateItem(initialSequence(3), 0) // [0, 0, 1, 2]
    const cuts = [cut(0, 30, 10), cut(1, 40, 10), cut(2, 50, 10), cut(3, 60, 10)]
    const request = buildExportRequest(resolveCuts(cuts, sequence), 30)
    expect(request?.imageIndices).toEqual([0, 1, 2])
    expect(request?.plan.cuts).toEqual([
      { imageIndex: 0, frameCount: 10 },
      { imageIndex: 0, frameCount: 10 },
      { imageIndex: 1, frameCount: 10 },
      { imageIndex: 2, frameCount: 10 },
    ])
    expect(request?.plan.leadFrames).toBe(30)
  })

  it('uploads only the images still in the order, in order of first use', () => {
    const sequence = [3, 1, 3]
    const cuts = [cut(0, 0, 5), cut(1, 5, 5), cut(2, 10, 5)]
    const request = buildExportRequest(resolveCuts(cuts, sequence), 30)
    expect(request?.imageIndices).toEqual([3, 1])
    expect(request?.plan.cuts.map((c) => c.imageIndex)).toEqual([0, 1, 0])
  })
})

describe('positionForGap and dropLineGap', () => {
  // Dragging item 1 of [a, b, c, d] into each gap 0..4.
  it.each([
    [0, 0, ['b', 'a', 'c', 'd']],
    [1, 1, ['a', 'b', 'c', 'd']],
    [2, 1, ['a', 'b', 'c', 'd']],
    [3, 2, ['a', 'c', 'b', 'd']],
    [4, 3, ['a', 'c', 'd', 'b']],
  ])('drops into gap %i at position %i', (gap, position, order) => {
    expect(positionForGap(1, gap)).toBe(position)
    const moved = moveItem([0, 1, 2, 3], 1, positionForGap(1, gap))
    expect(moved.map((i) => 'abcd'[i])).toEqual(order)
  })

  it('draws no line in the gaps on either side of the dragged item', () => {
    expect(dropLineGap(1, 1)).toBeUndefined()
    expect(dropLineGap(1, 2)).toBeUndefined()
  })

  it('draws the line in every other gap, including both ends', () => {
    expect(dropLineGap(1, 0)).toBe(0)
    expect(dropLineGap(1, 3)).toBe(3)
    expect(dropLineGap(1, 4)).toBe(4)
    expect(dropLineGap(0, 3)).toBe(3)
    expect(dropLineGap(3, 0)).toBe(0)
  })
})

describe('usedPositions', () => {
  it('marks the positions some cut shows', () => {
    expect(usedPositions([{ imageIndex: 0 }, { imageIndex: 2 }], 4)).toEqual([
      true,
      false,
      true,
      false,
    ])
  })

  it('marks nothing without cuts and is empty for an empty sequence', () => {
    expect(usedPositions([], 2)).toEqual([false, false])
    expect(usedPositions([], 0)).toEqual([])
  })

  it('ignores cuts past the sequence', () => {
    expect(usedPositions([{ imageIndex: 3 }], 2)).toEqual([false, false])
  })
})

describe('activePosition', () => {
  const cuts = [{ imageIndex: 0 }, { imageIndex: 2 }]

  it('gives the position of the cut on screen', () => {
    expect(activePosition(cuts, 0)).toBe(0)
    expect(activePosition(cuts, 1)).toBe(2)
  })

  it('gives -1 before the first cut and past the cuts', () => {
    expect(activePosition(cuts, -1)).toBe(-1)
    expect(activePosition(cuts, 2)).toBe(-1)
    expect(activePosition([], 0)).toBe(-1)
  })
})

describe('cutIndexOfPosition', () => {
  const cuts = [{ imageIndex: 0 }, { imageIndex: 2 }, { imageIndex: 3 }]

  it('finds the cut that shows the position', () => {
    expect(cutIndexOfPosition(cuts, 0)).toBe(0)
    expect(cutIndexOfPosition(cuts, 2)).toBe(1)
    expect(cutIndexOfPosition(cuts, 3)).toBe(2)
  })

  it('gives -1 for a position no cut shows', () => {
    expect(cutIndexOfPosition(cuts, 1)).toBe(-1)
    expect(cutIndexOfPosition(cuts, 4)).toBe(-1)
    expect(cutIndexOfPosition([], 0)).toBe(-1)
  })
})
