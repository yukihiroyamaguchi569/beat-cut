interface NamedFile {
  name: string
  type: string
}

// Numeric collation puts "2.png" before "10.png".
const collator = new Intl.Collator('ja', { numeric: true, sensitivity: 'base' })

/** Keep only image files and sort them by file name, comparing digit runs as numbers. */
export function pickImageFiles<T extends NamedFile>(files: readonly T[]): T[] {
  return files.filter((file) => file.type.startsWith('image/')).sort(compareByName)
}

function compareByName(a: NamedFile, b: NamedFile): number {
  // Fall back to code-point order so names equal under the collator still sort stably.
  return collator.compare(a.name, b.name) || (a.name < b.name ? -1 : Number(a.name > b.name))
}
