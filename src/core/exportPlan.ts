import type { Cut } from './cutTable'

/** The `plan` field of POST /api/export. */
export interface ExportPlan {
  fps: number
  /** Black frames before the first cut. */
  leadFrames: number
  /** imageIndex points into the uploaded images, in upload order. */
  cuts: { imageIndex: number; frameCount: number }[]
}

export interface ExportRequest {
  plan: ExportPlan
  /** Indices into the selected images, in the order to upload them. */
  imageIndices: number[]
}

/**
 * Turn the cut table into an export plan that uploads only the images it uses,
 * renumbered in order of first use. Returns undefined for an empty table.
 */
export function buildExportRequest(cuts: readonly Cut[], fps: number): ExportRequest | undefined {
  const first = cuts[0]
  if (!first) return undefined
  const uploadIndex = new Map<number, number>()
  const planCuts = cuts.map((cut) => {
    let index = uploadIndex.get(cut.imageIndex)
    if (index === undefined) {
      index = uploadIndex.size
      uploadIndex.set(cut.imageIndex, index)
    }
    return { imageIndex: index, frameCount: cut.frameCount }
  })
  return {
    plan: { fps, leadFrames: first.startFrame, cuts: planCuts },
    imageIndices: [...uploadIndex.keys()],
  }
}
