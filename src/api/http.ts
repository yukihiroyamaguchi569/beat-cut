import { errorDetail } from '../core/beatsResponse'

export const TIMEOUT_MESSAGE = 'サーバーの応答が時間内に返りませんでした'
const CONNECTION_MESSAGE =
  'サーバーにつながりません（npm run dev で起動しているか確かめてください）'

export interface PostFormOptions {
  fetch: typeof fetch
  timeoutMs: number
}

/**
 * POST a form and hand the response to `read`. Rejects with a user-facing message on
 * any failure; a timeout while waiting or while `read` consumes the body reads as a timeout.
 */
export async function postForm<T>(
  path: string,
  body: FormData,
  { fetch: fetchFn, timeoutMs }: PostFormOptions,
  read: (response: Response) => Promise<T>,
): Promise<T> {
  const controller = new AbortController()
  let timedOut = false
  const timer = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)
  try {
    let response: Response
    try {
      response = await fetchFn(path, { method: 'POST', body, signal: controller.signal })
    } catch {
      throw new Error(timedOut ? TIMEOUT_MESSAGE : CONNECTION_MESSAGE)
    }
    try {
      return await read(response)
    } catch (error) {
      // A body cut off by the timeout fails in some other way; report the timeout instead.
      if (timedOut) throw new Error(TIMEOUT_MESSAGE, { cause: error })
      throw error
    }
  } finally {
    clearTimeout(timer)
  }
}

/** Parsed JSON body, or undefined when the body is not JSON. */
export async function readJson(response: Response): Promise<unknown> {
  try {
    const json: unknown = await response.json()
    return json
  } catch {
    return undefined
  }
}

/** The error for a non-ok response: the server's `detail` if any, else the status. */
export function httpError(status: number, body: unknown): Error {
  return new Error(errorDetail(body) ?? `サーバーがエラーを返しました（HTTP ${status}）`)
}
