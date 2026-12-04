/** The header row of a CSV file, with quoted names and doubled quotes handled. */
export function csvHeaders(text: string): string[] {
  const line = (text.charCodeAt(0) === 0xfeff ? text.slice(1) : text).split(/\r?\n/, 1)[0] ?? ''
  const cells: string[] = []
  let cell = ''
  let quoted = false
  for (let i = 0; i < line.length; i++) {
    const c = line[i]
    if (c === '"' && quoted && line[i + 1] === '"') {
      cell += '"'
      i++
    } else if (c === '"') {
      quoted = !quoted
    } else if (c === ',' && !quoted) {
      cells.push(cell.trim())
      cell = ''
    } else {
      cell += c
    }
  }
  cells.push(cell.trim())
  return cells.filter(Boolean)
}

const norm = (v: string) => v.toLowerCase().replace(/[^a-z0-9]/g, '')

/** Guess which column feeds each field by comparing names. */
export function guessMapping(fields: string[], headers: string[]): Record<string, string> {
  const byName = new Map(headers.map((h) => [norm(h), h]))
  return Object.fromEntries(fields.map((f) => [f, byName.get(norm(f)) ?? '']))
}
