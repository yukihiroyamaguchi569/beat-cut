import { timeToX } from '../core/waveform'

export interface WaveformScene {
  /** Size on screen in CSS pixels. */
  width: number
  height: number
  /** Device pixels per CSS pixel. */
  ratio: number
  /** One height (0 to 1) per device pixel column. */
  peaks: readonly number[]
  beats: readonly number[]
  cutTimes: readonly number[]
  currentTime: number
  duration: number
}

interface Lines {
  times: readonly number[]
  color: string
  /** Line width in device pixels. */
  lineWidth: number
  alpha: number
}

/**
 * Draw the waveform with the beats (thin lines), the cut starts (thicker lines) and the play
 * position on it. The canvas is sized in device pixels, so it stays sharp on high-density screens.
 */
export function drawWaveform(canvas: HTMLCanvasElement, scene: WaveformScene): void {
  const width = Math.round(scene.width * scene.ratio)
  const height = Math.round(scene.height * scene.ratio)
  if (canvas.width !== width) canvas.width = width
  if (canvas.height !== height) canvas.height = height
  const context = canvas.getContext('2d')
  if (!context) return
  context.clearRect(0, 0, width, height)
  const style = getComputedStyle(canvas)
  const color = (name: string): string => style.getPropertyValue(name).trim()

  context.globalAlpha = 0.6
  context.fillStyle = color('--muted')
  scene.peaks.forEach((peak, x) => {
    const bar = Math.max(1, peak * height)
    context.fillRect(x, (height - bar) / 2, 1, bar)
  })

  const thin = Math.max(1, Math.round(scene.ratio))
  const lines: Lines[] = [
    { times: scene.beats, color: color('--text'), lineWidth: thin, alpha: 0.35 },
    { times: scene.cutTimes, color: color('--accent'), lineWidth: 2 * thin, alpha: 1 },
    { times: [scene.currentTime], color: color('--error'), lineWidth: 2 * thin, alpha: 1 },
  ]
  for (const set of lines) drawLines(context, set, scene.duration)
  context.globalAlpha = 1
}

function drawLines(context: CanvasRenderingContext2D, lines: Lines, duration: number): void {
  const { width, height } = context.canvas
  context.globalAlpha = lines.alpha
  context.fillStyle = lines.color
  for (const time of lines.times) {
    const x = Math.round(timeToX(time, duration, width) - lines.lineWidth / 2)
    context.fillRect(Math.min(width - lines.lineWidth, Math.max(0, x)), 0, lines.lineWidth, height)
  }
}
