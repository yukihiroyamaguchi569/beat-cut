import { describe, expect, it } from 'vitest'
import {
  extendSelection,
  formatRange,
  isSelected,
  originWithin,
  selectionRange,
  type Selection,
} from './selection'

describe('extendSelection', () => {
  it('picks the beat alone when nothing is selected', () => {
    expect(extendSelection(undefined, 7)).toEqual({ anchor: 7, focus: 7 })
  })

  it('stretches from the anchor to the beat, either way', () => {
    const selection: Selection = { anchor: 5, focus: 9 }
    expect(extendSelection(selection, 12)).toEqual({ anchor: 5, focus: 12 })
    expect(extendSelection(selection, 2)).toEqual({ anchor: 5, focus: 2 })
    expect(extendSelection(selection, 5)).toEqual({ anchor: 5, focus: 5 })
  })

  it('does not change its input', () => {
    const selection: Selection = { anchor: 1, focus: 2 }
    extendSelection(selection, 9)
    expect(selection).toEqual({ anchor: 1, focus: 2 })
  })
})

describe('selectionRange', () => {
  it('orders the ends, also for a right-to-left drag', () => {
    expect(selectionRange({ anchor: 3, focus: 8 })).toEqual({ first: 3, last: 8 })
    expect(selectionRange({ anchor: 8, focus: 3 })).toEqual({ first: 3, last: 8 })
    expect(selectionRange({ anchor: 4, focus: 4 })).toEqual({ first: 4, last: 4 })
  })
})

describe('isSelected', () => {
  it('includes both ends and nothing outside', () => {
    const selection: Selection = { anchor: 6, focus: 3 }
    expect([2, 3, 4, 6, 7].map((beat) => isSelected(selection, beat))).toEqual([
      false,
      true,
      true,
      true,
      false,
    ])
  })

  it('selects nothing without a selection', () => {
    expect(isSelected(undefined, 0)).toBe(false)
  })
})

describe('formatRange', () => {
  it('shows both ends in bars and beats from origin', () => {
    expect(formatRange({ first: 55, last: 62 }, 0)).toBe('14 小節 4 拍目 〜 16 小節 3 拍目')
    expect(formatRange({ first: 1, last: 4 }, 2)).toBe('頭の 1 拍前 〜 1 小節 3 拍目')
  })

  it('shows one position for a single beat', () => {
    expect(formatRange({ first: 4, last: 4 }, 0)).toBe('2 小節 1 拍目')
  })
})

describe('originWithin', () => {
  it('keeps an origin inside the beats', () => {
    expect(originWithin(0, 10)).toBe(0)
    expect(originWithin(9, 10)).toBe(9)
  })

  it('falls back to 0 when the origin is past the beats or not a beat index', () => {
    expect(originWithin(10, 10)).toBe(0)
    expect(originWithin(3, 0)).toBe(0)
    expect(originWithin(-1, 10)).toBe(0)
    expect(originWithin(1.5, 10)).toBe(0)
  })
})
