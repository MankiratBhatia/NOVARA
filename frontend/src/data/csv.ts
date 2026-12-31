/** Rows as CSV text (RFC 4180): every cell quoted, quotes doubled, CRLF between rows. */
export function toCsv(rows: readonly (readonly (string | number | null)[])[]): string {
  return rows.map((row) => row.map(cell).join(",")).join("\r\n");
}

/**
 * A text cell that a spreadsheet would run as a formula gets a leading apostrophe: titles come
 * from arXiv and are untrusted. Numbers are written as they are.
 */
function cell(value: string | number | null): string {
  if (value === null) return '""';
  if (typeof value === "number") return String(value);
  const safe = /^\s*[=+\-@\t\r]/.test(value) ? `'${value}` : value;
  return `"${safe.replaceAll('"', '""')}"`;
}

/** An address that downloads `csv`, made without a script or a server. */
export function csvHref(csv: string): string {
  // The byte-order mark tells spreadsheet programs the text is UTF-8.
  return `data:text/csv;charset=utf-8,${encodeURIComponent(`\uFEFF${csv}`)}`;
}
