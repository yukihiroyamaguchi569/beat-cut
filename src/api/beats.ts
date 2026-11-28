import { parseBeatsResponse, type BeatsResult } from '../core/beatsResponse'
import { httpError, postForm, readJson } from './http'

export const BEATS_TIMEOUT_MS = 60_000

export interface FetchBeatsOptions {
  fetch?: typeof fetch
  timeoutMs?: number
}

/** Upload the song to /api/beats. Rejects with a user-facing message on any failure. */
export async function fetchBeats(
  audio: Blob,
  { fetch: fetchFn = fetch, timeoutMs = BEATS_TIMEOUT_MS }: FetchBeatsOptions = {},
): Promise<BeatsResult> {
  const body = new FormData()
  body.append('audio', audio)
  return postForm('/api/beats', body, { fetch: fetchFn, timeoutMs }, async (response) => {
    const json = await readJson(response)
    if (!response.ok) throw httpError(response.status, json)
    return parseBeatsResponse(json)
  })
}
