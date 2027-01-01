/** Loads the page, and starts on its two main typefaces at once instead of after it. */
export async function loadLanding() {
  if ("fonts" in document) {
    for (const face of ['400 1em "Newsreader Variable"', '400 1em "Instrument Sans Variable"']) {
      // A typeface that fails to load leaves the page in its stand-in (styles/tokens.css).
      document.fonts.load(face).catch(() => undefined);
    }
  }
  return { default: (await import("./Landing")).Landing };
}
