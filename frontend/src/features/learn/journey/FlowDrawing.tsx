import { useId } from "react";
import type { JourneyDiagram } from "../../../api/types";
import { Scroller } from "./Scroller";

const STEP = 92;
const BOX = 46;

/**
 * A lesson's diagram: its boxes from top to bottom. An arrow between neighbours carries its label
 * beside it; any other goes round the right-hand side, further out the longer it is. The arrows
 * are also given as a list for a screen reader.
 */
export function FlowDrawing({ diagram }: { diagram: JourneyDiagram }) {
  const tip = useId();
  const top = new Map(diagram.nodes.map((n, i) => [n.id, 10 + i * STEP]));
  const name = new Map(diagram.nodes.map((n) => [n.id, n.text]));
  const edges = diagram.edges.map((e) => {
    const from = top.get(e.source) ?? 0;
    const to = top.get(e.target) ?? 0;
    return { ...e, from, to, far: to - from !== STEP };
  });
  const width = edges.some((e) => e.far) ? 330 : 440;
  const middle = 60 + width / 2;
  const side = 60 + width;
  return (
    <figure className="m-0 grid gap-2 rounded-card border border-line bg-surface p-4">
      <Scroller label="Diagram">
        <svg
          viewBox={`0 0 600 ${String(10 + (diagram.nodes.length - 1) * STEP + BOX + 10)}`}
          aria-hidden="true"
          className="block h-auto w-full max-w-[600px] min-w-[480px]"
        >
          <defs>
            <marker
              id={tip}
              viewBox="0 0 8 8"
              refX="7"
              refY="4"
              markerWidth="8"
              markerHeight="8"
              orient="auto"
            >
              <path d="M0 0L8 4L0 8z" className="fill-muted" />
            </marker>
          </defs>
          {diagram.nodes.map((n) => (
            <g key={n.id}>
              <rect
                x={60}
                y={top.get(n.id)}
                width={width}
                height={BOX}
                rx={8}
                className="fill-accent-soft stroke-accent"
              />
              <text
                x={middle}
                y={(top.get(n.id) ?? 0) + 28}
                textAnchor="middle"
                className="fill-ink text-[14px]"
              >
                {n.text}
              </text>
            </g>
          ))}
          {edges.map((e, i) => {
            const down = e.to > e.from;
            const start = e.from + (down ? 31 : 15);
            const end = e.to + (down ? 15 : 31);
            const out = side + 20 + Math.floor((22 * Math.abs(e.to - e.from)) / STEP);
            const path = e.far
              ? `M${String(side)} ${String(start)}C${String(out + 14)} ${String(start)} ${String(out + 14)} ${String(end)} ${String(side + 2)} ${String(end)}`
              : `M${String(middle)} ${String(e.from + BOX)}V${String(e.to - 2)}`;
            return (
              <g key={i}>
                <path
                  d={path}
                  markerEnd={`url(#${tip})`}
                  strokeWidth={1.5}
                  className="fill-none stroke-muted"
                />
                {e.text !== null && (
                  <text
                    x={e.far ? out + 10 : middle + 14}
                    y={e.far ? Math.floor((start + end) / 2) + 4 : e.from + 74}
                    className="fill-muted text-[13px]"
                  >
                    {e.text}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      </Scroller>
      <ul className="sr-only">
        {edges.map((e, i) => (
          <li key={i}>
            {name.get(e.source)} → {name.get(e.target)}
            {e.text !== null && `: ${e.text}`}
          </li>
        ))}
      </ul>
      <figcaption className="text-sm text-muted">{diagram.caption}</figcaption>
    </figure>
  );
}
