import { describe, expect, it } from 'vitest'
import { errorDetail, parseBeatsResponse } from './beatsResponse'

describe('parseBeatsResponse', () => {
  it('accepts a well-formed body', () => {
    expect(parseBeatsResponse({ beats: [0.5, 1], tempo: 120, duration: 3 })).toEqual({
      beats: [0.5, 1],
      tempo: 120,
      duration: 3,
    })
  })

  it('accepts empty beats and ignores extra fields', () => {
    expect(parseBeatsResponse({ beats: [], tempo: 0, duration: 0, extra: 'x' })).toEqual({
      beats: [],
      tempo: 0,
      duration: 0,
    })
  })

  it.each([
    ['null', null],
    ['a string', 'ok'],
    ['an array', [1, 2]],
    ['undefined', undefined],
  ])('rejects %s', (_, body) => {
    expect(() => parseBeatsResponse(body)).toThrow('サーバーの応答の形が正しくありません')
  })

  it.each([
    ['missing beats', { tempo: 1, duration: 1 }, 'beats'],
    ['beats not an array', { beats: '1,2', tempo: 1, duration: 1 }, 'beats'],
    ['a non-number beat', { beats: [1, '2'], tempo: 1, duration: 1 }, 'beats'],
    ['a NaN beat', { beats: [Number.NaN], tempo: 1, duration: 1 }, 'beats'],
    ['a negative beat', { beats: [-0.1, 1], tempo: 1, duration: 1 }, 'beats'],
    ['beats out of order', { beats: [1, 0.5], tempo: 1, duration: 1 }, 'beats'],
    ['a repeated beat', { beats: [0.5, 0.5], tempo: 1, duration: 1 }, 'beats'],
    ['missing tempo', { beats: [], duration: 1 }, 'tempo'],
    ['a negative tempo', { beats: [], tempo: -76, duration: 1 }, 'tempo'],
    ['a negative duration', { beats: [], tempo: 1, duration: -1 }, 'duration'],
    ['an infinite tempo', { beats: [], tempo: Infinity, duration: 1 }, 'tempo'],
    ['a string duration', { beats: [], tempo: 1, duration: '1' }, 'duration'],
    ['a null duration', { beats: [], tempo: 1, duration: null }, 'duration'],
  ])('rejects %s', (_, body, field) => {
    expect(() => parseBeatsResponse(body)).toThrow(`（${field}）`)
  })

  it('accepts a beat exactly at the end of the song', () => {
    expect(parseBeatsResponse({ beats: [1, 2], tempo: 60, duration: 2 }).beats).toEqual([1, 2])
  })

  it('rejects a beat after the end of the song', () => {
    expect(() => parseBeatsResponse({ beats: [1, 2.001], tempo: 60, duration: 2 })).toThrow(
      'beats が曲の長さを超えています',
    )
  })

  it('copies the beats array', () => {
    const beats = [1, 2]
    const result = parseBeatsResponse({ beats, tempo: 1, duration: 3 })
    expect(result.beats).not.toBe(beats)
  })
})

describe('errorDetail', () => {
  it('returns a non-empty string detail', () => {
    expect(errorDetail({ detail: 'ファイルが空です' })).toBe('ファイルが空です')
  })

  it.each([
    ['no body', undefined],
    ['null', null],
    ['no detail', { message: 'x' }],
    ['an empty detail', { detail: '' }],
    ['a non-string detail', { detail: [{ msg: 'x' }] }],
    ['an array body', ['detail']],
  ])('returns undefined for %s', (_, body) => {
    expect(errorDetail(body)).toBeUndefined()
  })
})
