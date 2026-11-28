import { describe, expect, it } from 'vitest'
import { pickImageFiles } from './imageFiles'

function file(name: string, type = 'image/png') {
  return { name, type }
}

function names(files: { name: string }[]): string[] {
  return files.map((f) => f.name)
}

describe('pickImageFiles', () => {
  it('sorts digit runs as numbers', () => {
    const result = pickImageFiles([file('10.png'), file('2.png'), file('1.png')])
    expect(names(result)).toEqual(['1.png', '2.png', '10.png'])
  })

  it('keeps zero-padded names in order', () => {
    const result = pickImageFiles([file('10.png'), file('02.png'), file('01.png')])
    expect(names(result)).toEqual(['01.png', '02.png', '10.png'])
  })

  it('sorts names with a common prefix by their number', () => {
    const result = pickImageFiles([file('cut-11.jpg'), file('cut-9.jpg'), file('cut-100.jpg')])
    expect(names(result)).toEqual(['cut-9.jpg', 'cut-11.jpg', 'cut-100.jpg'])
  })

  it('drops files that are not images', () => {
    const result = pickImageFiles([
      file('2.png'),
      file('.DS_Store', ''),
      file('notes.txt', 'text/plain'),
      file('1.jpg', 'image/jpeg'),
    ])
    expect(names(result)).toEqual(['1.jpg', '2.png'])
  })

  it('returns an empty list for no files or no images', () => {
    expect(pickImageFiles([])).toEqual([])
    expect(pickImageFiles([file('a.txt', 'text/plain')])).toEqual([])
  })

  it('orders names that differ only in case deterministically', () => {
    const a = pickImageFiles([file('a.png'), file('A.png')])
    const b = pickImageFiles([file('A.png'), file('a.png')])
    expect(names(a)).toEqual(names(b))
  })

  it('keeps the original objects and does not change the input', () => {
    const input = [file('2.png'), file('1.png')]
    const result = pickImageFiles(input)
    expect(result[0]).toBe(input[1])
    expect(names(input)).toEqual(['2.png', '1.png'])
  })
})
