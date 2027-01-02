# Landing page design system: "Modern Academic Editorial"

The look of the public landing page (`/`), built on 2027-01-01, and the base for redesigning the
rest of the app later. The values live in `frontend/src/features/landing/styles/tokens.css`, scoped
to `.landing`; the app's own tokens (`src/styles/tokens.css`) are unchanged.

**The idea.** A reader's desk: a warm desk, white sheets on it, ink, and a pen in one or two
colours. Papers and lessons are the pictures. Underleaf (underleaf.xyz) was studied for its
principles only (sheets on a desk, large light serif, a dark pill menu, the product shown first,
little motion). It is GPL-3, and no code or art was copied from it.

## Colours

| Token | Value | Use |
|---|---|---|
| `--desk` | `#f5f4f1` | Page background |
| `--sheet` / `--sunk` | `#ffffff` / `#faf9f7` | Sheets / side columns and citation bars inside them |
| `--line` / `--line-strong` | `#e6e4df` / `#cfcbc2` | Borders / borders of controls |
| `--ink` / `--soft` | `#1c1b1a` / `#65635f` | Text / secondary text |
| `--night` | `#1c1b1a` | Menu, filled button, one dark section per page at most |
| `--orange` | `#d9682b` | The paper's own words, the chosen thing |
| `--violet` | `#6b58d3` | Explanation and definitions |
| `--sage` | `#527567` | Supporting information, used least |

Each accent has a `-text` shade for small type and a `-wash` for fills. The plain accents pass only
for large type and shapes (3:1). `styles/tokens.test.ts` measures every pair in use. Most of the
page stays neutral; no gradients.

## Type

Newsreader 400 for headlines, quotations and names of ideas; Instrument Sans for everything you
operate or read at length; IBM Plex Mono only for dates, ids, counts and lesson numbers.

| Role | Size | Line height |
|---|---|---|
| Hero | `--t-hero`, to 90px | 1.05 |
| Section | `--t-section`, to 58px | 1.06 |
| Feature | `--t-feature`, 26 to 34px | 1.14 |
| Lead text | `--t-lede`, 17 to 20px | 1.5 |
| Body / controls / details | 17 / 15 / 13px | 1.6 / 1.5 / 1.5 |

Headlines are balanced, weight 400, tracking about -0.02em. Emphasis comes from colour, not weight
or italics (the italic font is another 147 kB).

Until a typeface arrives, a system font scaled to the same width stands in (`@font-face` with
`size-adjust` in `tokens.css`). Without it, a slow phone showed a layout shift of 0.21; now it is
below 0.001. Check this again when a typeface changes.

## Space, corners, shadows

- Sheets at most 1312px wide, content 1200px, the demo 1000px; page edge 12 to 24px.
- Sections 88 to 144px apart.
- Corners: sheets 20 to 30px, the demo 16 to 20px, small parts 6 to 10px, controls fully round.
  Paper itself has nearly square corners (4px or less), so it reads as paper.
- Three shadows only: sheet, paper, demo. They separate layers; they are not decoration.

## Surfaces

Desk, then sheet, then sunken area. Not everything gets a box: headings, tabs and questions sit
directly on the desk. One dark section gives the page its turning point.

## Buttons and controls

- One filled dark button per group, with a light outlined one or an underlined link beside it. At
  least 44px high (48px for main actions).
- `↗` means leaving the page for the app or arXiv, `→` means going on to one topic.
- A choice between a few things is a row of pills; the chosen one is filled with ink.

## Illustration

Original inline SVG: ink outlines of 1.5 to 2.4px, flat fills from the tokens, no shading. The
recurring objects are the paper sheet, the lens, the thread and the card index. Each drawing
explains something (attention between words, a passage pulled from files, noise becoming a shape).
Drawings are hidden from screen readers when the text beside them says the same.

## Interaction

- **The lens.** A dotted technical word shows its plain meaning in a small ink-ringed note, on
  hover, focus or tap; Escape closes it (`components/Term.tsx`).
- **The passage stays.** When a view changes, the citation does not move.
- **Two ends of one thread.** Choosing a plain sentence marks its words in the paper and draws the
  line between them (`useBoxes.ts`).
- **A list beside every drawing.** What can be clicked in a picture can also be chosen from a list.

## Motion

`cubic-bezier(0.16, 1, 0.3, 1)`. Hover 180ms, menu 320ms, product changes 420ms, entrances 600ms
with a 14px rise. Things appear once; nothing loops, pins or takes over scrolling. With reduced
motion everything stands finished, and content is hidden only by a browser that can reveal it.

## Accessibility rules

One `h1`, headings in order, landmarks with names; 4.5:1 for small text, 3:1 for large type and
shapes; every action by keyboard with a visible ring; touch targets of 44px on phones; no sideways
scrolling from 320px up. Invented teaching numbers are labelled as invented, and quotes, names and
counts are checked against recorded data (`data/*.test.ts`).

## Extending it to the app (the Map only, so far)

The Map uses this look since 2027-01-01 (`frontend/src/features/map/`): the same desk, sheets,
pen colours, dark menu and type, with five more pen colours for topics of up to eight groups and
a dark version, which the landing page does not have. The rest of this section is not built.

What the Map adds to the look (2027-01-02):

- **Controls:** pills for Map or List, the concept types and the year, one search field (Find on
  map), then one line of counts whose last figure leads to the names behind it. The guide ("How to
  read this map") and the three lists of papers open under that line and are closed at first.
- **What a thing is, before it is chosen:** a small "Group" over a hand's name; the type and the
  number of papers on a tag.
- **Lines:** grey for every link, orange for what is chosen, dotted for "often appears with", and
  dark dashes for the second of two compared concepts, which also carry the letters A and B. Never
  colour alone.
- **Dashed tag:** a concept of one paper, there only while it is chosen.
- **A sheet's title** goes towards the concepts, never over the controls or the sheet itself, and
  cannot be clicked. The button of a sheet is the strip that the next sheet leaves in sight.
- **Under 640px of desk** the tags come first, the hands follow one under another, and no threads
  are drawn; the Inspector is a sheet from the bottom and holds everything the threads say. The
  drawing is what a phone opens with.
- **Guide and tour:** "How to read this map" opens with what the map is for and a button, "Take the
  tour". The tour is a card at the foot of the window and an orange ring around one real thing at a
  time; the card never covers what it points at. It waits for the reader, never starts by itself,
  and the map stays usable behind it.
- **Nothing is said by position:** the guide says so, and that size counts only the papers chosen.

1. Move the tokens to `src/styles/tokens.css` and design the dark theme, which this page does not
   have. That is the first decision to make.
2. **Atlas:** topics as the card index or drawn topic panels, in place of plain rows.
3. **Workspace:** one sheet on the desk. The map uses the fans of papers with the list beside it;
   the timeline lays the same paper sheets along the years (built 2 January 2027): solid sheets
   above the line for the papers of the map, dashed ones below it for works they cite that are not
   on it, and the same two marks beside the titles in the story under the line. Citations between
   papers of the map are threads, solid to what the chosen sheet cites and dashed from what cites it;
   the reading walk uses the map tour's card and ring.
4. **Lesson reader:** the demo's three parts at full size: path, lesson, source. Terms use the lens.
5. **Course creation:** one sheet, one question at a time, with the cost stated in mono.
