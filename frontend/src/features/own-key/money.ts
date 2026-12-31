/** "$4.00"; a cost under a cent says so. */
export function dollars(usd: number): string {
  return usd > 0 && usd < 0.01 ? "less than $0.01" : `$${usd.toFixed(2)}`;
}

/** What was typed as a maximum, within what the model and the site accept; else null. */
export function parseMaximum(text: string, min: number, max: number): number | null {
  if (!/^\d{1,3}(\.\d{1,2})?$/.test(text.trim())) return null;
  const usd = Number(text);
  return usd >= min && usd <= max ? usd : null;
}
