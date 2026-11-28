import type { BeatSpan } from '../core/rowWave'

export interface RowWaveScene {
  /** Size on screen in CSS pixels. */
  width: number
  height: number
  /** Device pixels per CSS pixel. */
  ratio: number
  /** One height (0 to 1) per device pixel column. */
  peaks: readonly number[]
  spans: readonly BeatSpan[]
  /** The play position is in this row, which gets a stronger background. */
  playing: boolean
}

/**
 * Draw one row's waveform on its background, with a thin line at each beat and a stronger one
 * at each bar start.
 * The canvas is sized in device pixels, so it stays sharp on high-density screens. Colours
 * come from the CSS variables, so call this again when the colour scheme changes.
 */
export function drawRowWave(canvas: HTMLCanvasElement, scene: RowWaveScene): void {
  const width = Math.round(scene.width * scene.ratio)
  const height = Math.round(scene.height * scene.ratio)
  if (canvas.width !== width) canvas.width = width
  if (canvas.height !== height) canvas.height = height
  const context = canvas.getContext('2d')
  if (!context) return
  context.clearRect(0, 0, width, height)
  const style = getComputedStyle(canvas)
  const color = (name: string): string => style.getPropertyValue(name).trim()

  // Only under the beats, so columns without a beat stay empty.
  context.fillStyle = color(scene.playing ? '--wave-bg-playing' : '--wave-bg')
  for (const span of scene.spans) {
    const left = Math.round(span.left * scene.ratio)
    context.fillRect(left, 0, Math.round(span.right * scene.ratio) - left, height)
  }

  context.globalAlpha = 0.6
  context.fillStyle = color('--muted')
  scene.peaks.forEach((peak, x) => {
    if (peak <= 0) return
    const bar = Math.max(1, peak * height)
    context.fillRect(x, (height - bar) / 2, 1, bar)
  })

  const line = Math.max(1, Math.round(scene.ratio))
  context.fillStyle = color('--text')
  for (const span of scene.spans) {
    context.globalAlpha = span.barStart ? 0.6 : 0.2
    const x = Math.min(width - line, Math.round(span.left * scene.ratio))
    context.fillRect(x, 0, line, height)
  }
  context.globalAlpha = 1
}
