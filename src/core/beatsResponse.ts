export interface BeatsResult {
  /** Beat times in seconds. */
  beats: number[]
  /** Estimated tempo in BPM. */
  tempo: number
  /** Song length in seconds. */
  duration: number
}

const INVALID_RESPONSE = 'サーバーの応答の形が正しくありません'

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isNonNegativeNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value) && value >= 0
}

function isStrictlyAscending(values: readonly number[]): boolean {
  return values.every((value, i) => i === 0 || value > (values[i - 1] ?? value))
}

/** Check the shape of a /api/beats response body. Throws a user-facing message when wrong. */
export function parseBeatsResponse(body: unknown): BeatsResult {
  if (!isRecord(body)) throw new Error(INVALID_RESPONSE)
  const { beats, tempo, duration } = body
  if (!isNonNegativeNumber(tempo)) throw new Error(`${INVALID_RESPONSE}（tempo）`)
  if (!isNonNegativeNumber(duration)) throw new Error(`${INVALID_RESPONSE}（duration）`)
  if (!Array.isArray(beats) || !beats.every(isNonNegativeNumber) || !isStrictlyAscending(beats)) {
    throw new Error(`${INVALID_RESPONSE}（beats）`)
  }
  if (beats.some((beat) => beat > duration)) {
    throw new Error(`${INVALID_RESPONSE}（beats が曲の長さを超えています）`)
  }
  return { beats: [...beats], tempo, duration }
}

/** The server's `detail` message from an error body, if it is a non-empty string. */
export function errorDetail(body: unknown): string | undefined {
  if (!isRecord(body)) return undefined
  const { detail } = body
  return typeof detail === 'string' && detail !== '' ? detail : undefined
}
