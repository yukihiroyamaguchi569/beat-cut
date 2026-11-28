import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ExportPlan } from '../core/exportPlan'
import { EXPORT_TIMEOUT_MS, exportVideo, type ExportInput } from './export'

const plan: ExportPlan = {
  fps: 30,
  leadFrames: 299,
  cuts: [
    { imageIndex: 0, frameCount: 25 },
    { imageIndex: 1, frameCount: 26 },
  ],
}
const input: ExportInput = {
  audio: new File(['ID3'], 'song.mp3', { type: 'audio/mpeg' }),
  images: [
    new File(['first'], '10.png', { type: 'image/png' }),
    new File(['second'], '2.png', { type: 'image/png' }),
  ],
  plan,
}

function mp4Response(body: BodyInit = 'ftypisom', contentType = 'video/mp4'): Response {
  return new Response(body, { status: 200, headers: { 'Content-Type': contentType } })
}

function jsonResponse(body: unknown, status: number): Response {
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

describe('exportVideo: success', () => {
  it('posts audio, images in order and the plan JSON to /api/export, and returns the MP4', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () => mp4Response())
    const video = await exportVideo(input, { fetch: fetchFn })
    expect(await video.text()).toBe('ftypisom')
    expect(fetchFn).toHaveBeenCalledTimes(1)
    const [url, init] = fetchFn.mock.calls[0] ?? []
    expect(url).toBe('/api/export')
    expect(init?.method).toBe('POST')
    expect(init?.signal).toBeInstanceOf(AbortSignal)
    const body = init?.body
    if (!(body instanceof FormData)) throw new Error('body is not FormData')
    expect([...body.keys()]).toEqual(['audio', 'images', 'images', 'plan'])
    const audio = body.get('audio')
    expect(audio instanceof File && (await audio.text())).toBe('ID3')
    const images = await Promise.all(
      body.getAll('images').map((image) => (image instanceof File ? image.text() : image)),
    )
    expect(images).toEqual(['first', 'second'])
    const sentPlan = body.get('plan')
    expect(typeof sentPlan === 'string' && JSON.parse(sentPlan)).toEqual(plan)
  })

  it('accepts a Content-Type with parameters and other casing', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () => mp4Response('x', 'Video/MP4; charset=binary'))
    await expect(exportVideo(input, { fetch: fetchFn })).resolves.toBeInstanceOf(Blob)
  })

  it('waits longer than the server limit of 600 seconds by default', () => {
    expect(EXPORT_TIMEOUT_MS).toBeGreaterThan(600_000)
  })

  it('clears the timeout after success', async () => {
    vi.useFakeTimers()
    await exportVideo(input, { fetch: vi.fn<typeof fetch>(async () => mp4Response()) })
    expect(vi.getTimerCount()).toBe(0)
  })
})

describe('exportVideo: failures', () => {
  it('aborts and reports a timeout when the server does not answer in time', async () => {
    vi.useFakeTimers()
    const fetchFn = hangingFetch()
    const promise = exportVideo(input, { fetch: fetchFn })
    const assertion = expect(promise).rejects.toThrow('サーバーの応答が時間内に返りませんでした')
    await vi.advanceTimersByTimeAsync(EXPORT_TIMEOUT_MS - 1)
    expect(fetchFn.mock.calls[0]?.[1]?.signal?.aborted).toBe(false)
    await vi.advanceTimersByTimeAsync(1)
    await assertion
    expect(fetchFn.mock.calls[0]?.[1]?.signal?.aborted).toBe(true)
  })

  it('reports a timeout that hits while the video is being downloaded', async () => {
    vi.useFakeTimers()
    const fetchFn = vi.fn<typeof fetch>(async (_input, init) => {
      const stream = new ReadableStream({
        start(controller) {
          controller.enqueue(new TextEncoder().encode('ftyp'))
          init?.signal?.addEventListener('abort', () => controller.error(new Error('aborted')))
        },
      })
      return mp4Response(stream)
    })
    const promise = exportVideo(input, { fetch: fetchFn, timeoutMs: 10 })
    const assertion = expect(promise).rejects.toThrow('時間内に返りませんでした')
    await vi.advanceTimersByTimeAsync(10)
    await assertion
  })

  it('reports a connection failure', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () => {
      throw new TypeError('Failed to fetch')
    })
    await expect(exportVideo(input, { fetch: fetchFn })).rejects.toThrow('サーバーにつながりません')
    expect(fetchFn).toHaveBeenCalledTimes(1)
  })

  it('reports a connection cut while the video is being downloaded', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () => {
      const stream = new ReadableStream({
        start(controller) {
          controller.enqueue(new TextEncoder().encode('ftyp'))
          controller.error(new TypeError('network error'))
        },
      })
      return mp4Response(stream)
    })
    await expect(exportVideo(input, { fetch: fetchFn })).rejects.toThrow(
      '動画を受け取る途中で通信が切れました',
    )
  })

  it('shows the server detail for an HTTP error', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () =>
      jsonResponse({ detail: 'FFmpeg が見つかりません' }, 500),
    )
    await expect(exportVideo(input, { fetch: fetchFn })).rejects.toThrow('FFmpeg が見つかりません')
  })

  it('shows the status for an HTTP error without detail', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () => new Response('Bad Gateway', { status: 502 }))
    await expect(exportVideo(input, { fetch: fetchFn })).rejects.toThrow(
      'サーバーがエラーを返しました（HTTP 502）',
    )
  })

  it('does not treat an MP4 body as success when the status is an error', async () => {
    const fetchFn = vi.fn<typeof fetch>(
      async () => new Response('ftyp', { status: 500, headers: { 'Content-Type': 'video/mp4' } }),
    )
    await expect(exportVideo(input, { fetch: fetchFn })).rejects.toThrow('HTTP 500')
  })

  it('rejects a success response that is not video/mp4', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () => mp4Response('<html>', 'text/html'))
    await expect(exportVideo(input, { fetch: fetchFn })).rejects.toThrow(
      'サーバーの応答が MP4 の動画ではありません',
    )
  })

  it('rejects a success response without Content-Type', async () => {
    const fetchFn = vi.fn<typeof fetch>(
      async () => new Response(new Uint8Array([1]), { status: 200 }),
    )
    await expect(exportVideo(input, { fetch: fetchFn })).rejects.toThrow('MP4 の動画ではありません')
  })

  it('rejects an empty MP4', async () => {
    const fetchFn = vi.fn<typeof fetch>(async () => mp4Response(''))
    await expect(exportVideo(input, { fetch: fetchFn })).rejects.toThrow(
      'サーバーから空の動画が返りました',
    )
  })

  it('clears the timeout after a failure', async () => {
    vi.useFakeTimers()
    const fetchFn = vi.fn<typeof fetch>(async () => jsonResponse({ detail: 'x' }, 400))
    await expect(exportVideo(input, { fetch: fetchFn })).rejects.toThrow()
    expect(vi.getTimerCount()).toBe(0)
  })
})
