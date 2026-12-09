export function parseCsvPreview(text: string, truncated = false, limit = 6): string[][] {
  const input = text.replace(/^\uFEFF/, '')
  const rows: string[][] = []
  let row: string[] = [], field = '', quoted = false
  const finish = () => { row.push(field); if (row.some(c => c.trim())) rows.push(row); row = []; field = '' }
  for (let i=0; i<input.length && rows.length<limit; i++) {
    const c = input[i]
    if (c === '"') { if (quoted && input[i+1] === '"') { field += '"'; i++ } else quoted = !quoted }
    else if (!quoted && c === ',') { row.push(field); field = '' }
    else if (!quoted && (c === '\n' || c === '\r')) { if(c==='\r' && input[i+1]==='\n') i++; finish() }
    else field += c
  }
  if (!truncated && !quoted && rows.length<limit && (row.length || field)) finish()
  return rows
}
