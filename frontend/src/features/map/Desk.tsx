import {
  useCallback,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent,
  type MouseEvent,
  type PointerEvent,
} from "react";
import { relationWords, type Concept, type VisibleMap } from "../../data/graphModel";
import { themeToken, type LandscapeModel } from "../../data/landscapeModel";
import type { Selection } from "../workspace/workspaceUrl";
import {
  capital,
  CARD,
  handsOf,
  papersOf,
  PULL,
  tagSize,
  tagsOf,
  thread,
  threadEnd,
  type Hand,
  type Point,
  type Sheet,
} from "./hands";

interface Spot {
  left: number;
  top: number;
  width: number;
  height: number;
}
type Spots = ReadonlyMap<string, Spot>;

/** The places of every `[data-spot]` element on the desk, before any turning or lifting. */
function measure(desk: HTMLElement): Spots {
  const spots = new Map<string, Spot>();
  for (const el of desk.querySelectorAll<HTMLElement>("[data-spot]")) {
    let left = 0;
    let top = 0;
    for (
      let at: Element | null = el;
      at instanceof HTMLElement && at !== desk;
      at = at.offsetParent
    ) {
      left += at.offsetLeft;
      top += at.offsetTop;
    }
    spots.set(el.dataset.spot ?? "", {
      left,
      top,
      width: el.offsetWidth,
      height: el.offsetHeight,
    });
  }
  return spots;
}

const placeOf = (e: MouseEvent) => `${String(e.clientX)},${String(e.clientY)}`;
const key = (id: number) => `concept:${String(id)}`;

/**
 * The map as a desk: papers are sheets in fanned hands, one hand per theme, and the concepts
 * that several papers share lie between them as tags. Choosing a tag pulls its papers out of
 * their hands, each on its thread. Every sheet, tag and hand is a button that opens the
 * Inspector; the threads repeat what the buttons and the list say.
 */
export function Desk({
  map,
  model,
  selection,
  select,
}: {
  map: VisibleMap;
  model: LandscapeModel;
  selection: Selection | null;
  select: (selection: Selection) => void;
}) {
  const desk = useRef<HTMLDivElement>(null);
  const [spots, setSpots] = useState<Spots>(new Map());
  const [width, setWidth] = useState(1300);
  const [over, setOver] = useState<number | null>(null);
  const [noted, setNoted] = useState<string | null>(null);

  const hands = useMemo(() => handsOf(map, model, width), [map, model, width]);
  const { rows, own } = useMemo(() => tagsOf(map, hands, width), [map, hands, width]);
  const shared = useMemo(() => rows.flat(), [rows]);
  const conceptById = useMemo(() => new Map(map.concepts.map((c) => [c.id, c])), [map]);

  useLayoutEffect(() => {
    const el = desk.current;
    if (el === null) return;
    const update = () => {
      setSpots(measure(el));
      // Hidden or unmeasurable (width 0): the rows keep the last width.
      if (el.clientWidth > 0) setWidth(el.clientWidth);
    };
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(update);
    observer.observe(el);
    if ("fonts" in document) void document.fonts.ready.then(update);
    return () => {
      observer.disconnect();
    };
  }, [hands, rows]);

  // What is pulled out: a concept under the pointer first, then what is selected.
  const picked =
    conceptById.get(over ?? -1) ??
    (selection?.kind === "concept" ? conceptById.get(selection.id) : undefined);
  const paper = picked === undefined && selection?.kind === "paper" ? selection.arxivId : null;
  const rank = picked === undefined && selection?.kind === "theme" ? selection.rank : null;
  const pulled = new Set(
    picked !== undefined ? papersOf(picked) : paper !== null ? [paper] : ([] as string[]),
  );
  const litTags = new Set(
    picked !== undefined
      ? [picked.id, ...picked.related.map((r) => r.id)]
      : paper !== null
        ? shared.filter((c) => papersOf(c).includes(paper)).map((c) => c.id)
        : [],
  );
  const busy = picked !== undefined || paper !== null || rank !== null;

  const sheetAt = useMemo(() => {
    const at = new Map<string, { hand: Hand; sheet: Sheet }>();
    for (const hand of hands) for (const sheet of hand.sheets) at.set(sheet.id, { hand, sheet });
    return at;
  }, [hands]);

  const tagEnd = (id: number, towards: number): Point | null => {
    const spot = spots.get(key(id));
    if (spot === undefined || spot.width === 0) return null;
    const below = towards > spot.top + spot.height / 2;
    return { x: spot.left + 15, y: below ? spot.top + spot.height : spot.top };
  };
  const sheetEnd = (id: string): Point | null => {
    const found = sheetAt.get(id);
    const spot = spots.get(`paper:${id}`);
    if (found === undefined || spot === undefined || spot.width === 0) return null;
    return threadEnd(spot, found.sheet, found.hand.side, pulled.has(id));
  };

  /** At rest: one thread from a concept to each hand that holds papers of it, thicker for more. */
  const resting = shared.flatMap((concept, i) => {
    const ids = new Set(papersOf(concept));
    return hands.flatMap((hand) => {
      const count = hand.sheets.filter((s) => ids.has(s.id)).length;
      const spot = spots.get(`hand:${String(hand.themeId)}`);
      if (count === 0 || spot === undefined || spot.width === 0) return [];
      const to = {
        x: spot.left + spot.width / 2 + (i - (shared.length - 1) / 2) * 7,
        y: hand.side === "top" ? spot.top + CARD.height - 2 : spot.top + 2,
      };
      const from = tagEnd(concept.id, to.y);
      return from === null
        ? []
        : [
            {
              id: `${String(concept.id)}>${String(hand.themeId)}`,
              d: thread(from, to),
              width: Math.min(1.25 + (count - 1) * 0.55, 5),
            },
          ];
    });
  });

  /** Pulled: one thread to each paper, and a broken one to a concept it often appears with. */
  const tight: { id: string; d: string; related?: true }[] = [];
  const tie = (conceptId: number, paperId: string) => {
    const to = sheetEnd(paperId);
    const from = to && tagEnd(conceptId, to.y);
    if (to && from) tight.push({ id: `${String(conceptId)}>${paperId}`, d: thread(from, to) });
  };
  if (picked !== undefined) {
    if (spots.has(key(picked.id))) for (const id of papersOf(picked)) tie(picked.id, id);
    for (const { id } of picked.related) {
      const a = spots.get(key(picked.id));
      const b = spots.get(key(id));
      if (a === undefined || b === undefined || a.width === 0) continue;
      const from = { x: a.left + a.width / 2, y: a.top + a.height };
      const to = { x: b.left + b.width / 2, y: b.top + b.height };
      const sink = Math.max(from.y, to.y) + 34;
      tight.push({
        id: `related>${String(id)}`,
        related: true,
        d: `M${String(from.x)} ${String(from.y)}C${String(from.x)} ${String(sink)} ${String(to.x)} ${String(sink)} ${String(to.x)} ${String(to.y)}`,
      });
    }
  }
  if (paper !== null) {
    for (const id of litTags) tie(id, paper);
    for (const link of map.paperLinks) {
      if (link.source !== paper && link.target !== paper) continue;
      const from = sheetEnd(link.source);
      const to = sheetEnd(link.target);
      if (from && to) tight.push({ id: `${link.source}>${link.target}`, d: thread(from, to) });
    }
  }

  const note = noted === null ? null : noteFor(noted);
  function noteFor(id: string) {
    const spot = spots.get(`paper:${id}`);
    const found = sheetAt.get(id);
    const doc = model.paperById.get(id);
    if (spot === undefined || found === undefined || doc === undefined) return null;
    const top = found.hand.side === "top";
    const out = found.sheet.sag;
    return {
      title: doc.title,
      year: doc.year,
      own: own.get(id) ?? [],
      side: found.hand.side,
      style: {
        "--x": `${String(spot.left + CARD.width / 2)}px`,
        top: top
          ? spot.top + Math.min(out, 0) - 12
          : spot.top + CARD.height + Math.max(out, 0) + 12,
      } as CSSProperties,
    };
  }

  // Choosing something opens the Inspector, which narrows the desk: what then slides under a
  // pointer that has not moved was not pointed at, so it must not light up.
  const clickedAt = useRef("");
  const pointed = useCallback((e: PointerEvent, then: () => void) => {
    if (e.pointerType !== "mouse" || placeOf(e) === clickedAt.current) return;
    clickedAt.current = "";
    then();
  }, []);
  const choose = useCallback(
    (e: MouseEvent, next: Selection) => {
      clickedAt.current = placeOf(e);
      setOver(null);
      setNoted(null);
      select(next);
    },
    [select],
  );

  return (
    <div className="desk" ref={desk} data-busy={busy || undefined}>
      <svg className="desk-threads" aria-hidden="true" focusable="false">
        <g className="desk-slack">
          {resting.map((t) => (
            <path key={t.id} d={t.d} strokeWidth={t.width} />
          ))}
        </g>
        {tight.map((t) => (
          <path
            key={t.id}
            className={t.related ? "desk-related" : "desk-tight"}
            d={t.d}
            pathLength={t.related ? undefined : 1}
          />
        ))}
      </svg>

      <div className="desk-tags" role="group" aria-label="Concepts that several papers share">
        {shared.length === 0 && (
          <p className="desk-none">No concept is linked to more than one of these papers.</p>
        )}
        {rows.map((row, i) => (
          <div key={i} className="desk-tag-row">
            {row.map((c) => (
              <Tag
                key={c.id}
                concept={c}
                pressed={selection?.kind === "concept" && selection.id === c.id}
                lit={litTags.has(c.id)}
                onPoint={(e) => {
                  pointed(e, () => {
                    setOver(c.id);
                  });
                }}
                onLeave={() => {
                  setOver(null);
                }}
                onPick={(e) => {
                  choose(e, { kind: "concept", id: c.id });
                }}
              />
            ))}
          </div>
        ))}
      </div>

      {(["top", "bottom"] as const).map((side) => (
        <div key={side} className="desk-row" data-side={side}>
          {hands
            .filter((h) => h.side === side)
            .map((hand) => (
              <HandOfPapers
                key={hand.themeId}
                hand={hand}
                model={model}
                own={own}
                pulled={pulled}
                chosen={selection?.kind === "paper" ? selection.arxivId : null}
                lit={rank === hand.rank}
                onNote={setNoted}
                pointed={pointed}
                choose={choose}
              />
            ))}
        </div>
      ))}

      {note !== null && (
        <div className="desk-note" data-side={note.side} style={note.style} aria-hidden="true">
          <p>{note.title}</p>
          <p className="desk-note-more">
            <span>{note.year ?? "Year not stated"}</span>
            {note.own.map((c) => (
              <span key={c.id} className="desk-note-own">
                {relationWords(c.papers[0]?.relation ?? "", "paper")} {c.label}
              </span>
            ))}
          </p>
        </div>
      )}
    </div>
  );
}

/** A concept on a paper tag, larger when more papers are linked to it. */
function Tag({
  concept,
  pressed,
  lit,
  onPoint,
  onLeave,
  onPick,
}: {
  concept: Concept;
  pressed: boolean;
  lit: boolean;
  onPoint: (e: PointerEvent) => void;
  onLeave: () => void;
  onPick: (e: MouseEvent) => void;
}) {
  const count = papersOf(concept).length;
  return (
    <button
      type="button"
      className="desk-tag"
      data-spot={key(concept.id)}
      data-lit={lit || undefined}
      aria-pressed={pressed}
      style={{ "--size": `${String(tagSize(count))}px` } as CSSProperties}
      onClick={onPick}
      onPointerMove={onPoint}
      onPointerLeave={onLeave}
    >
      <span>{concept.label}</span>
      <span className="desk-count">
        <span className="sr-only">, </span>
        {count}
        <span className="sr-only"> papers</span>
      </span>
    </button>
  );
}

/** One theme's papers. Tab reaches the hand once; the arrow keys walk through its sheets. */
function HandOfPapers({
  hand,
  model,
  own,
  pulled,
  chosen,
  lit,
  onNote,
  pointed,
  choose,
}: {
  hand: Hand;
  model: LandscapeModel;
  own: ReadonlyMap<string, Concept[]>;
  pulled: ReadonlySet<string>;
  chosen: string | null;
  lit: boolean;
  onNote: (id: string | null) => void;
  pointed: (e: PointerEvent, then: () => void) => void;
  choose: (e: MouseEvent, next: Selection) => void;
}) {
  const [last, setLast] = useState<string | null>(null);
  const theme = model.themeById.get(hand.themeId);
  const name = capital(model.shortTitle.get(hand.themeId) ?? theme?.title ?? "");
  const ids = hand.sheets.map((s) => s.id);
  const stop = [last, chosen].find((id) => id !== null && ids.includes(id)) ?? ids[0];

  const walk = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    const buttons = [...e.currentTarget.querySelectorAll("button")];
    const at = buttons.findIndex((b) => b === document.activeElement);
    const to =
      e.key === "Home"
        ? 0
        : e.key === "End"
          ? buttons.length - 1
          : step === undefined
            ? -1
            : at + step;
    const next = buttons[to];
    if (next === undefined) return;
    e.preventDefault();
    next.focus();
  };

  return (
    <section
      className={`hand hand-${themeToken(hand.rank)}`}
      data-side={hand.side}
      data-lit={lit || undefined}
      aria-labelledby={`hand-${String(hand.themeId)}`}
      style={{ "--most": ids.length } as CSSProperties}
    >
      <h3 id={`hand-${String(hand.themeId)}`}>
        <button
          type="button"
          aria-pressed={lit}
          title={theme?.title}
          onClick={(e) => {
            choose(e, { kind: "theme", rank: hand.rank });
          }}
        >
          <span>{name}</span>
          <span className="desk-count">
            <span className="sr-only">, </span>
            {ids.length}
            <span className="sr-only">{ids.length === 1 ? " paper" : " papers"}</span>
          </span>
        </button>
      </h3>
      <div className="hand-rows" onKeyDown={walk}>
        {hand.rows.map((row, r) => (
          <div
            key={r}
            className="sheets"
            data-spot={r === 0 ? `hand:${String(hand.themeId)}` : undefined}
            style={{ "--n": row.length } as CSSProperties}
          >
            {row.map((sheet, i) => {
              const paper = model.paperById.get(sheet.id);
              const flags = own.get(sheet.id)?.length ?? 0;
              const year = paper?.year;
              return (
                <button
                  key={sheet.id}
                  type="button"
                  className="sheet"
                  data-spot={`paper:${sheet.id}`}
                  data-pulled={pulled.has(sheet.id) || undefined}
                  aria-pressed={chosen === sheet.id}
                  tabIndex={sheet.id === stop ? 0 : -1}
                  style={
                    {
                      "--i": i,
                      "--turn": `${sheet.turn.toFixed(2)}deg`,
                      "--sag": `${sheet.sag.toFixed(1)}px`,
                      "--pull": `${String(hand.side === "top" ? PULL : -PULL)}px`,
                    } as CSSProperties
                  }
                  onClick={(e) => {
                    choose(e, { kind: "paper", arxivId: sheet.id });
                  }}
                  onPointerMove={(e) => {
                    pointed(e, () => {
                      onNote(sheet.id);
                    });
                  }}
                  onPointerLeave={() => {
                    onNote(null);
                  }}
                  onFocus={(e) => {
                    setLast(sheet.id);
                    if (e.currentTarget.matches(":focus-visible")) onNote(sheet.id);
                  }}
                  onBlur={() => {
                    onNote(null);
                  }}
                >
                  <span className="sr-only">
                    {paper?.title ?? sheet.id}, {year ?? "year not stated"}
                  </span>
                  <span className="sheet-face" aria-hidden="true">
                    {flags > 0 && <span className="sheet-flag" />}
                    <span className="sheet-print" />
                    <span className="sheet-year">
                      {year != null && (
                        <>
                          <span>’</span>
                          {String(year).slice(2)}
                        </>
                      )}
                    </span>
                  </span>
                </button>
              );
            })}
          </div>
        ))}
      </div>
    </section>
  );
}
