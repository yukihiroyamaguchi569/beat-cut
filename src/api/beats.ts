import { errorDetail, parseBeatsResponse, type BeatsResult } from '../core/beatsResponse'

export const BEATS_TIMEOUT_MS = 60_000
const TIMEOUT_MESSAGE = 'サーバーの応答が時間内に返りませんでした'

export interface FetchBeatsOptions {
  fetch?: typeof fetch
  timeoutMs?: number
}

/** Upload the song to /api/beats. Rejects with a user-facing message on any failure. */
export async function fetchBeats(
  audio: Blob,
  { fetch: fetchFn = fetch, timeoutMs = BEATS_TIMEOUT_MS }: FetchBeatsOptions = {},
): Promise<BeatsResult> {
  const controller = new AbortController()
  let timedOut = false
  const timer = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)
  try {
    const body = new FormData()
    body.append('audio', audio)
    const response = await request(fetchFn, body, controller.signal, () => timedOut)
    const json = await readJson(response)
    // A body cut off by the timeout reads as non-JSON; report the timeout instead.
    if (timedOut) throw new Error(TIMEOUT_MESSAGE)
    if (!response.ok) {
      throw new Error(
        errorDetail(json) ?? `サーバーがエラーを返しました（HTTP ${response.status}）`,
      )
    }
    return parseBeatsResponse(json)
  } finally {
    clearTimeout(timer)
  }
}

async function request(
  fetchFn: typeof fetch,
  body: FormData,
  signal: AbortSignal,
  isTimedOut: () => boolean,
): Promise<Response> {
  try {
    return await fetchFn('/api/beats', { method: 'POST', body, signal })
  } catch {
    throw new Error(
      isTimedOut()
        ? TIMEOUT_MESSAGE
        : 'サーバーにつながりません（npm run dev で起動しているか確かめてください）',
    )
  }
}

/** Parsed JSON body, or undefined when the body is not JSON. */
async function readJson(response: Response): Promise<unknown> {
  try {
    const json: unknown = await response.json()
    return json
  } catch {
    return undefined
  }
}
