import type { JourneyCalculation } from "../../../api/types";
import { Scroller } from "./Scroller";

type Item = JourneyCalculation["items"][number];
const CELL = "border-b border-line px-2 py-1.5 text-left";
const NUMBER = `${CELL} text-right whitespace-nowrap tabular-nums`;

/** One bar per item, its length the calculated result; the numbers are beside it as text. */
function Bars({ block }: { block: JourneyCalculation }) {
  const top = Math.max(1, ...block.items.map((i) => Math.abs(i.result ?? 0)));
  const given = block.columns.join(" · ") || "value";
  return (
    <ul className="grid gap-3">
      {block.items.map((item) => (
        <li key={item.label} className="grid gap-1">
          <span className="flex flex-wrap justify-between gap-x-4 text-sm">
            <span>
              {item.label}{" "}
              <span className="text-muted">
                ({given} {item.shown_values.join(" · ")})
              </span>
            </span>
            <strong className="tabular-nums">{item.shown_result}</strong>
          </span>
          <svg
            viewBox="0 0 100 4"
            preserveAspectRatio="none"
            aria-hidden="true"
            className="block h-3 w-full"
          >
            <rect width={100} height={4} className="fill-tone-2" />
            <rect
              width={Math.max(0.5, (100 * Math.abs(item.result ?? 0)) / top)}
              height={4}
              className="fill-accent"
            />
          </svg>
        </li>
      ))}
    </ul>
  );
}

/** Items with two values as points; the blend (or what they are compared with) is an open ring. */
function Plane({ block }: { block: JourneyCalculation }) {
  const special = block.total ?? block.query;
  const points = [
    ...block.items.map((item) => ({ item, ring: false })),
    ...(special === null ? [] : [{ item: special, ring: true }]),
  ].map(({ item, ring }) => ({
    ring,
    label: item === block.total ? "the blend" : item.label,
    where: item.shown_values.join(", "),
    a: item.values[0] ?? 0,
    b: item.values[1] ?? 0,
  }));
  const all = points.flatMap((p) => [p.a, p.b]);
  const high = Math.max(1, ...all.map(Math.abs)) * 1.15;
  const low = all.every((v) => v >= 0) ? 0 : -high;
  const x = (v: number) => 60 + (460 * (v - low)) / (high - low);
  const y = (v: number) => 290 - (260 * (v - low)) / (high - low);
  return (
    <Scroller label="Drawing of the points">
      {/* The table below holds every number shown here. */}
      <svg
        viewBox="0 0 600 320"
        aria-hidden="true"
        className="block h-auto w-full max-w-[600px] min-w-[480px]"
      >
        <path d="M60 20V290H530" className="fill-none stroke-muted" />
        <text x={530} y={312} textAnchor="end" className="fill-muted text-[13px]">
          more {block.columns[0] ?? "of the first value"}
        </text>
        <text x={60} y={13} className="fill-muted text-[13px]">
          more {block.columns[1] ?? "of the second value"}
        </text>
        {/* Cosine compares directions, so the directions are drawn. */}
        {block.function === "cosine" &&
          points.map((p) => (
            <path
              key={p.label}
              d={`M${String(x(0))} ${String(y(0))}L${String(x(p.a))} ${String(y(p.b))}`}
              className="fill-none stroke-muted"
            />
          ))}
        {points.map((p) => {
          const text = `${p.label} (${p.where})`;
          // About 8 units a character: a long label near the edge goes to the left of its dot.
          const left = x(p.a) + 13 + 8 * text.length > 600 && x(p.a) > 300;
          return (
            <g key={p.label}>
              <circle
                cx={x(p.a)}
                cy={y(p.b)}
                r={p.ring ? 8 : 6}
                strokeWidth={p.ring ? 3 : 0}
                className={p.ring ? "fill-surface stroke-accent" : "fill-accent"}
              />
              <text
                x={x(p.a) + (left ? -13 : 13)}
                y={y(p.b) + (left ? -12 : 5)}
                textAnchor={left ? "end" : "start"}
                className="fill-ink text-[14px]"
              >
                {text}
              </text>
            </g>
          );
        })}
      </svg>
    </Scroller>
  );
}

/** Every number of the calculation, so it can be followed by hand. */
function Numbers({ block }: { block: JourneyCalculation }) {
  const names =
    block.columns.length > 0
      ? block.columns
      : (block.items[0]?.values ?? []).map((_, i) => `value ${String(i + 1)}`);
  const blend = block.total !== null;
  const amount = block.shares ? "share" : "times";
  const row = (item: Item, last: string | null) => (
    <tr key={item.label}>
      <th scope="row" className={`${CELL} font-normal`}>
        {item.label}
      </th>
      {item.shown_values.map((v, i) => (
        <td key={i} className={NUMBER}>
          {v}
        </td>
      ))}
      <td className={NUMBER}>{last}</td>
    </tr>
  );
  return (
    <Scroller label="Table of the numbers">
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr className="text-muted">
            <td className={CELL} />
            {blend && (
              <th scope="col" className={NUMBER}>
                {amount}
              </th>
            )}
            {names.map((n) => (
              <th key={n} scope="col" className={NUMBER}>
                {blend ? `${amount} × ${n}` : n}
              </th>
            ))}
            {!blend && (
              <th scope="col" className={NUMBER}>
                result
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {block.total === null ? (
            <>
              {block.query !== null && row(block.query, null)}
              {block.items.map((item) => row(item, item.shown_result))}
            </>
          ) : (
            <>
              {block.items.map((item) => (
                <tr key={item.label}>
                  <th scope="row" className={`${CELL} font-normal`}>
                    {item.label}
                  </th>
                  <td className={NUMBER}>{item.shown_weight}</td>
                  {item.shown_products.map((product, i) => (
                    <td key={i} className={NUMBER}>
                      {item.shown_weight} × {item.shown_values[i]} = {product}
                    </td>
                  ))}
                </tr>
              ))}
              <tr className="font-semibold">
                <th scope="row" className={CELL}>
                  {block.total.label}
                </th>
                <td className={NUMBER} />
                {block.total.shown_values.map((v, i) => (
                  <td key={i} className={NUMBER}>
                    {v}
                  </td>
                ))}
              </tr>
            </>
          )}
        </tbody>
      </table>
    </Scroller>
  );
}

/**
 * A worked calculation. The API computes every number and sends the text to show for it; nothing
 * is calculated here except where to draw it. A view this page does not draw (`heat`, used by no
 * lesson yet) still shows its table.
 */
export function CalculationFigure({ block }: { block: JourneyCalculation }) {
  return (
    <figure className="m-0 grid min-w-0 gap-4 rounded-card border border-line bg-surface p-4">
      <figcaption className="grid gap-1">
        <span className="text-[13px] text-muted">Made-up numbers, calculated here</span>
        <strong>{block.question}</strong>
      </figcaption>
      {block.view === "plane" && <Plane block={block} />}
      {block.view === "bars" ? <Bars block={block} /> : <Numbers block={block} />}
      {block.sentences.map((s, i) => (
        <p key={i}>{s}</p>
      ))}
    </figure>
  );
}
