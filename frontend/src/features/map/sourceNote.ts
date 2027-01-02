/**
 * Stored text is shown exactly as it is. When it plainly carries the source's own markup or page
 * words, this is what to say beside it; null when there is nothing to say.
 */
export function sourceNote(text: string): string | null {
  const tex = /\\[a-zA-Z]{2,}|\$[^$\n]+\$|[_^]\{[^}]*\}/.test(text);
  const page = /\b(?:Download|View)\s+PDF\b/i.test(text);
  if (tex && page) return "Shown as stored, with the source’s formula code and page words.";
  if (tex) return "Shown as stored, with the source’s formula code.";
  return page ? "Shown as stored, with words from the source’s page." : null;
}
