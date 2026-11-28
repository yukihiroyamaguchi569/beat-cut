import { ref } from 'vue'
import { exportVideo } from '../api/export'
import type { Cut } from '../core/cutTable'
import { buildExportRequest } from '../core/exportPlan'

const EXPORT_FILENAME = 'beat-cut.mp4'
// Revoking right after the click can cancel the download in some browsers.
const REVOKE_DELAY_MS = 60_000

/** Export the cut table as of the call to MP4 and save it as a browser download. */
export function useExport() {
  const exporting = ref(false)
  const error = ref<string>()

  async function start(
    audio: Blob | undefined,
    images: readonly Blob[],
    cuts: readonly Cut[],
    fps: number,
  ): Promise<void> {
    const request = buildExportRequest(cuts, fps)
    if (exporting.value || !audio || !request) return
    exporting.value = true
    error.value = undefined
    try {
      const video = await exportVideo({
        audio,
        images: request.imageIndices.flatMap((index) => images[index] ?? []),
        plan: request.plan,
      })
      saveDownload(video, EXPORT_FILENAME)
    } catch (e) {
      error.value = e instanceof Error ? e.message : String(e)
    } finally {
      exporting.value = false
    }
  }

  return { exporting, error, start }
}

function saveDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), REVOKE_DELAY_MS)
}
