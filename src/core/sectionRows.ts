import type { Section } from './cutTable'

/**
 * One section as typed into the form. Vue's v-model on a number input gives a number,
 * or '' while the field is empty.
 */
export interface SectionRow {
  start: FieldValue
  beatsPerImage: FieldValue
  /** Empty means "until the next section". */
  count: FieldValue
}

type FieldValue = string | number

export const DEFAULT_SECTION_ROW: Readonly<SectionRow> = { start: 0, beatsPerImage: 4, count: '' }

/** Turn the form rows into sections. Throws a user-facing message for a missing or non-numeric field. */
export function toSections(rows: readonly SectionRow[]): Section[] {
  return rows.map((row, i) => {
    const label = `区間 ${i + 1}`
    const start = toNumber(row.start, `${label}の開始時刻`)
    const beatsPerImage = toNumber(row.beatsPerImage, `${label}の「何拍で 1 枚」`)
    if (isBlank(row.count)) return { start, beatsPerImage }
    return { start, beatsPerImage, count: toNumber(row.count, `${label}の枚数`) }
  })
}

function isBlank(field: FieldValue): boolean {
  return String(field).trim() === ''
}

function toNumber(field: FieldValue, name: string): number {
  if (isBlank(field)) throw new Error(`${name}を入れてください`)
  const value = Number(field)
  if (!Number.isFinite(value)) throw new Error(`${name}は数で入れてください: ${field}`)
  return value
}
