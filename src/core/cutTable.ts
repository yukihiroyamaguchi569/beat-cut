export interface Cut {
  /** 0-based index of the image shown. */
  imageIndex: number
  /** Switch time in seconds (before rounding to frames). */
  startTime: number
  startFrame: number
  frameCount: number
}

export interface SwitchCutInput {
  /** Beat times in seconds, strictly ascending. */
  beats: readonly number[]
  /** Beat indices to switch on, strictly ascending. Switches past imageCount are ignored. */
  switches: readonly number[]
  imageCount: number
  /** Song length in seconds. */
  duration: number
  fps?: number
}

const DEFAULT_FPS = 30

/** Cuts that switch on the chosen beats; the last image stays until the song ends. */
export function buildCutTableFromSwitches(input: SwitchCutInput): Cut[] {
  const fps = input.fps ?? DEFAULT_FPS
  validateCommon(input, fps)
  validateSwitches(input.switches, input.beats, input.duration)
  const switchTimes = input.switches
    .slice(0, input.imageCount)
    .map((beat) => input.beats[beat] ?? input.duration)
  return toCuts(switchTimes, Math.round(input.duration * fps), fps)
}

function toCuts(switchTimes: readonly number[], endFrame: number, fps: number): Cut[] {
  const frames = switchTimes.map((t) => Math.round(t * fps))
  const cuts: Cut[] = []
  switchTimes.forEach((startTime, imageIndex) => {
    const startFrame = frames[imageIndex] ?? endFrame
    const frameCount = (frames[imageIndex + 1] ?? endFrame) - startFrame
    if (frameCount > 0) cuts.push({ imageIndex, startTime, startFrame, frameCount })
  })
  return cuts
}

function validateCommon(
  input: Pick<SwitchCutInput, 'beats' | 'imageCount' | 'duration'>,
  fps: number,
): void {
  if (!Number.isFinite(fps) || fps <= 0) throw new Error(`fps must be a positive number: ${fps}`)
  if (!Number.isInteger(input.imageCount) || input.imageCount < 0) {
    throw new Error(`imageCount must be a non-negative integer: ${input.imageCount}`)
  }
  assertTime(input.duration, 'duration')
  // Every switch time is checked to be below duration, so this bounds every frame number.
  if (!Number.isSafeInteger(Math.round(input.duration * fps))) {
    throw new Error(`song length in frames is too large: duration=${input.duration}, fps=${fps}`)
  }
  validateBeats(input.beats)
}

function assertTime(value: number, name: string): void {
  if (!Number.isFinite(value) || value < 0) {
    throw new Error(`${name} must be a non-negative finite number: ${value}`)
  }
}

function validateBeats(beats: readonly number[]): void {
  beats.forEach((beat, i) => {
    assertTime(beat, `beats[${i}]`)
    const prev = beats[i - 1]
    if (prev !== undefined && beat <= prev) {
      throw new Error(`beats must be strictly ascending: beats[${i}]=${beat} after ${prev}`)
    }
  })
}

function validateSwitches(
  switches: readonly number[],
  beats: readonly number[],
  duration: number,
): void {
  switches.forEach((beat, i) => {
    const name = `switches[${i}]`
    const time = beats[beat]
    if (!Number.isInteger(beat) || time === undefined) {
      throw new Error(`${name} must be a beat index below ${beats.length}: ${beat}`)
    }
    if (time >= duration) {
      throw new Error(`${name} must be a beat before the song ends (${duration}): ${time}`)
    }
    const prev = switches[i - 1]
    if (prev !== undefined && beat <= prev) {
      throw new Error(`switches must be strictly ascending: ${name}=${beat} after ${prev}`)
    }
  })
}
