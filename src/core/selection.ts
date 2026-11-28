import { formatBarBeat } from './bars'

/**
 * A range of beats picked on the timeline. `anchor` is where the pick started
 * (Shift extends from it); `focus` is the other end. Either may be the larger.
 */
export interface Selection {
  anchor: number
  focus: number
}

export interface BeatRange {
  first: number
  last: number
}

/** Shift + press: pick `beat` alone, or stretch an existing selection from its anchor to `beat`. */
export function extendSelection(selection: Selection | undefined, beat: number): Selection {
  return { anchor: selection?.anchor ?? beat, focus: beat }
}

/** The beats covered, lowest first. */
export function selectionRange(selection: Selection): BeatRange {
  return {
    first: Math.min(selection.anchor, selection.focus),
    last: Math.max(selection.anchor, selection.focus),
  }
}

export function isSelected(selection: Selection | undefined, beat: number): boolean {
  if (!selection) return false
  const { first, last } = selectionRange(selection)
  return beat >= first && beat <= last
}

/** "14 小節 4 拍目 〜 16 小節 3 拍目", or one position when a single beat is picked. */
export function formatRange(range: BeatRange, origin: number): string {
  const first = formatBarBeat(range.first, origin)
  return range.first === range.last ? first : `${first} 〜 ${formatBarBeat(range.last, origin)}`
}

/** `origin` if it is a beat index below `beatCount`, else 0 (the default first beat of bar 1). */
export function originWithin(origin: number, beatCount: number): number {
  return Number.isInteger(origin) && origin >= 0 && origin < beatCount ? origin : 0
}
