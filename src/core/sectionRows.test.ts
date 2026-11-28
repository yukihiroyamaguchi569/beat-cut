import { describe, expect, it } from 'vitest'
import { DEFAULT_SECTION_ROW, toSections } from './sectionRows'

describe('toSections', () => {
  it('converts the default row to a section without count', () => {
    expect(toSections([DEFAULT_SECTION_ROW])).toEqual([{ start: 0, beatsPerImage: 4 }])
  })

  it('accepts numbers and numeric strings', () => {
    expect(
      toSections([
        { start: 9.967, beatsPerImage: 1, count: 6 },
        { start: '17.167', beatsPerImage: '2', count: '8' },
      ]),
    ).toEqual([
      { start: 9.967, beatsPerImage: 1, count: 6 },
      { start: 17.167, beatsPerImage: 2, count: 8 },
    ])
  })

  it('treats a blank count as "until the next section"', () => {
    expect(toSections([{ start: 1, beatsPerImage: 2, count: '  ' }])).toEqual([
      { start: 1, beatsPerImage: 2 },
    ])
  })

  it('returns no sections for no rows', () => {
    expect(toSections([])).toEqual([])
  })

  it('names the row and field that is empty', () => {
    expect(() =>
      toSections([DEFAULT_SECTION_ROW, { start: '', beatsPerImage: 4, count: '' }]),
    ).toThrow('区間 2の開始時刻を入れてください')
    expect(() => toSections([{ start: 0, beatsPerImage: '', count: '' }])).toThrow(
      '区間 1の「何拍で 1 枚」を入れてください',
    )
  })

  it('rejects text that is not a number', () => {
    expect(() => toSections([{ start: 'abc', beatsPerImage: 4, count: '' }])).toThrow(
      '区間 1の開始時刻は数で入れてください: abc',
    )
    expect(() => toSections([{ start: 0, beatsPerImage: 4, count: '1e999' }])).toThrow(
      '区間 1の枚数は数で入れてください',
    )
  })

  it('leaves range checks to buildCutTable', () => {
    // Negative or fractional values pass through; buildCutTable reports them.
    expect(toSections([{ start: -1, beatsPerImage: 1.5, count: 0 }])).toEqual([
      { start: -1, beatsPerImage: 1.5, count: 0 },
    ])
  })
})
