import type { ExportPlan } from '../core/exportPlan'
import { httpError, postForm, readJson } from './http'

/** The server gives FFmpeg 600 seconds; leave room for the upload and the download. */
export const EXPORT_TIMEOUT_MS = 660_000

export interface ExportInput {
  audio: Blob
  /** Uploaded in this order, so plan.cuts[].imageIndex points into this list. */
  images: readonly Blob[]
  plan: ExportPlan
}

export interface ExportVideoOptions {
  fetch?: typeof fetch
  timeoutMs?: number
}

/** Upload the song, images and plan to /api/export and return the MP4. */
export async function exportVideo(
  { audio, images, plan }: ExportInput,
  { fetch: fetchFn = fetch, timeoutMs = EXPORT_TIMEOUT_MS }: ExportVideoOptions = {},
): Promise<Blob> {
  const body = new FormData()
  body.append('audio', audio)
  images.forEach((image) => body.append('images', image))
  body.append('plan', JSON.stringify(plan))
  return postForm('/api/export', body, { fetch: fetchFn, timeoutMs }, async (response) => {
    if (!response.ok) throw httpError(response.status, await readJson(response))
    if (!isMp4(response.headers.get('Content-Type'))) {
      throw new Error('サーバーの応答が MP4 の動画ではありません')
    }
    const video = await readBlob(response)
    if (video.size === 0) throw new Error('サーバーから空の動画が返りました')
    return video
  })
}

async function readBlob(response: Response): Promise<Blob> {
  try {
    return await response.blob()
  } catch (error) {
    throw new Error('動画を受け取る途中で通信が切れました', { cause: error })
  }
}

function isMp4(contentType: string | null): boolean {
  return contentType?.split(';')[0]?.trim().toLowerCase() === 'video/mp4'
}
