import { describe, expect, it } from 'vitest'
import { cancel, dragTo, endDrag, IDLE, press, startDrag, type PickState } from './beatPicker'

const click = (beat: number, shift = false, keyboard = false) => ({ beat, shift, keyboard })

/** Down on `from`, over each of `path`, up, then the click the browser sends to `clickOn`. */
function drag(state: PickState, from: number, path: number[], clickOn?: number) {
  let s = startDrag(state, from)
  for (const beat of path) s = dragTo(s, beat)
  s = endDrag(s)
  return clickOn === undefined ? { state: s, toggle: false } : press(s, click(clickOn))
}

describe('a plain press', () => {
  it('toggles and drops the selection', () => {
    const selected: PickState = { selection: { anchor: 2, focus: 5 }, dragged: false }
    const result = drag(selected, 7, [], 7)
    expect(result.toggle).toBe(true)
    expect(result.state.selection).toBeUndefined()
  })

  it('toggles from the keyboard without any pointer event', () => {
    expect(press(IDLE, click(3, false, true))).toEqual({ state: IDLE, toggle: true })
  })
})

describe('dragging', () => {
  it('selects from the first cell to the one under the pointer', () => {
    const result = drag(IDLE, 8, [9, 10, 15])
    expect(result.state.selection).toEqual({ anchor: 8, focus: 15 })
  })

  it('selects right to left', () => {
    expect(drag(IDLE, 23, [22, 17]).state.selection).toEqual({ anchor: 23, focus: 17 })
  })

  it('does not toggle on the click that ends it, even back on the first cell', () => {
    const result = drag(IDLE, 4, [5, 4], 4)
    expect(result.toggle).toBe(false)
    expect(result.state.selection).toEqual({ anchor: 4, focus: 4 })
    // The next plain press toggles again.
    expect(drag(result.state, 4, [], 4).toggle).toBe(true)
  })

  it('keeps the old selection while the pointer stays on the first cell', () => {
    const selected: PickState = { selection: { anchor: 1, focus: 2 }, dragged: false }
    expect(dragTo(startDrag(selected, 6), 6).selection).toEqual({ anchor: 1, focus: 2 })
  })

  it('ignores the pointer passing over cells with no drag started', () => {
    expect(dragTo(IDLE, 4)).toBe(IDLE)
    expect(dragTo(endDrag(drag(IDLE, 1, [2]).state), 6).selection).toEqual({ anchor: 1, focus: 2 })
  })

  it('lets a keyboard press toggle right after a drag', () => {
    const afterDrag = drag(IDLE, 1, [3]).state
    expect(press(afterDrag, click(5, false, true)).toggle).toBe(true)
  })
})

describe('Shift + press', () => {
  it('picks one cell without toggling, then stretches from the anchor', () => {
    const one = press(IDLE, click(7, true))
    expect(one).toEqual({
      state: { selection: { anchor: 7, focus: 7 }, dragged: false },
      toggle: false,
    })
    const stretched = press(one.state, click(4, true))
    expect(stretched.state.selection).toEqual({ anchor: 7, focus: 4 })
    expect(stretched.toggle).toBe(false)
  })

  it('stretches a dragged selection from where the drag started', () => {
    const dragged = drag(IDLE, 10, [12]).state
    expect(press(dragged, click(20, true)).state.selection).toEqual({ anchor: 10, focus: 20 })
  })
})

describe('cancel', () => {
  it('drops the selection', () => {
    expect(cancel({ selection: { anchor: 1, focus: 3 }, dragged: false })).toEqual(IDLE)
  })

  it('ends a drag in progress so moving on does not bring the selection back', () => {
    let s = dragTo(startDrag(IDLE, 2), 5)
    s = cancel(s)
    expect(s.selection).toBeUndefined()
    s = dragTo(s, 7)
    expect(s.selection).toBeUndefined()
    // The click that ends the cancelled drag does not toggle either.
    expect(press(endDrag(s), click(2)).toggle).toBe(false)
  })
})
