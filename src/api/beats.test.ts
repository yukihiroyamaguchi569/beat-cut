import { afterEach, describe, expect, it, vi } from 'vitest'
import { BEATS_TIMEOUT_MS, fetchBeats } from './beats'

const audio = new Blob(['RIFF'], { type: 'audio/wav' })

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

/** A fake fetch that never answers on its own and rejects once its signal aborts. */
function hangingFetch() {
  return vi.fn<typeof fetch>(
    (_input, init) =>
      new Promise<Response>((_, reject) => {
        init?.signal?.addEventListener('abort', () =>
          reject(new DOMException('aborted', 'AbortError')),
        )
      }),
  )
}

afterEach(() => {
  vi.useRealTimers()
})

describe('fetchBeats: success', () => {
  it('posts the song as multipart "audio" to /api/beats and returns the parsed result', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () =>
      jsonResponse({ beats: [0.5, 1.2], tempo: 76, duration: 47.16 }),
    )
    const result = await fetchBeats(audio, { fetch: fetchFn })
    expect(result).toEqual({ beats: [0.5, 1.2], tempo: 76, duration: 47.16 })
    expect(fetchFn).toHaveBeenCalledTimes(1)
    const [url, init] = fetchFn.mock.calls[0] ?? []
    expect(url).toBe('/api/beats')
    expect(init?.method).toBe('POST')
    const body = init?.body
    expect(body).toBeInstanceOf(FormData)
    expect(body instanceof FormData && body.get('audio')).toBeInstanceOf(Blob)
    expect(init?.signal).toBeInstanceOf(AbortSignal)
  })

  it('uses a 60 second timeout by default', () => {
    expect(BEATS_TIMEOUT_MS).toBe(60_000)
  })

  it('clears the timeout after success, so it never aborts later', async () => {
    vi.useFakeTimers()
    let signal: AbortSignal | undefined
    const fetchFn = vi.fn<typeof fetch>(async (_input, init) => {
      signal = init?.signal ?? undefined
      return jsonResponse({ beats: [], tempo: 1, duration: 1 })
    })
    await fetchBeats(audio, { fetch: fetchFn })
    vi.advanceTimersByTime(BEATS_TIMEOUT_MS * 2)
    expect(signal?.aborted).toBe(false)
    expect(vi.getTimerCount()).toBe(0)
  })
})

describe('fetchBeats: failures', () => {
  it('aborts the request and reports a timeout when the server does not answer in time', async () => {
    vi.useFakeTimers()
    const fetchFn = hangingFetch()
    const promise = fetchBeats(audio, { fetch: fetchFn })
    const assertion = expect(promise).rejects.toThrow('サーバーの応答が時間内に返りませんでした')
    await vi.advanceTimersByTimeAsync(BEATS_TIMEOUT_MS - 1)
    expect(fetchFn.mock.calls[0]?.[1]?.signal?.aborted).toBe(false)
    await vi.advanceTimersByTimeAsync(1)
    await assertion
    expect(fetchFn.mock.calls[0]?.[1]?.signal?.aborted).toBe(true)
  })

  it('honours a custom timeout', async () => {
    vi.useFakeTimers()
    const promise = fetchBeats(audio, { fetch: hangingFetch(), timeoutMs: 10 })
    const assertion = expect(promise).rejects.toThrow('時間内に返りませんでした')
    await vi.advanceTimersByTimeAsync(10)
    await assertion
  })

  it('reports a timeout that hits while the body is being read', async () => {
    vi.useFakeTimers()
    const fetchFn = vi.fn<typeof fetch>(async (_input, init) => {
      const stream = new ReadableStream({
        start(controller) {
          init?.signal?.addEventListener('abort', () => controller.error(new Error('aborted')))
        },
      })
      return new Response(stream, { status: 200 })
    })
    const promise = fetchBeats(audio, { fetch: fetchFn, timeoutMs: 10 })
    const assertion = expect(promise).rejects.toThrow('時間内に返りませんでした')
    await vi.advanceTimersByTimeAsync(10)
    await assertion
  })

  it('reports a connection failure', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () => {
      throw new TypeError('Failed to fetch')
    })
    await expect(fetchBeats(audio, { fetch: fetchFn })).rejects.toThrow('サーバーにつながりません')
    expect(fetchFn).toHaveBeenCalledTimes(1)
  })

  it('shows the server detail for an HTTP error', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () =>
      jsonResponse({ detail: '曲のファイルを読めません' }, 400),
    )
    await expect(fetchBeats(audio, { fetch: fetchFn })).rejects.toThrow('曲のファイルを読めません')
  })

  it('shows the status for an HTTP error without detail', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () => new Response('Bad Gateway', { status: 502 }))
    await expect(fetchBeats(audio, { fetch: fetchFn })).rejects.toThrow(
      'サーバーがエラーを返しました（HTTP 502）',
    )
  })

  it('does not treat a well-formed body as success when the status is an error', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () =>
      jsonResponse({ beats: [], tempo: 1, duration: 1 }, 500),
    )
    await expect(fetchBeats(audio, { fetch: fetchFn })).rejects.toThrow('HTTP 500')
  })

  it('rejects a success response with the wrong shape', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () =>
      jsonResponse({ beats: 'none', tempo: 1, duration: 1 }),
    )
    await expect(fetchBeats(audio, { fetch: fetchFn })).rejects.toThrow(
      'サーバーの応答の形が正しくありません（beats）',
    )
  })

  it('rejects a success response that is not JSON', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () => new Response('<html>', { status: 200 }))
    await expect(fetchBeats(audio, { fetch: fetchFn })).rejects.toThrow(
      'サーバーの応答の形が正しくありません',
    )
  })

  it('clears the timeout after a failure', async () => {
    vi.useFakeTimers()
    const fetchFn = vi.fn<typeof fetch>(async () => {
      throw new TypeError('Failed to fetch')
    })
    await expect(fetchBeats(audio, { fetch: fetchFn })).rejects.toThrow()
    expect(vi.getTimerCount()).toBe(0)
  })
})
