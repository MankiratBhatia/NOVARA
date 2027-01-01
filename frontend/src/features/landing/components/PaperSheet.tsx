import type { ReactNode } from "react";
import { ATTENTION_PAPER } from "../data/lesson";

/** Lines of text too small to read: a page seen from a distance. Widths are in percent. */
export function Greek({ widths, small }: { widths: readonly number[]; small?: boolean }) {
  const [step, line] = small === true ? [11, 3.5] : [18, 5];
  return (
    <svg className="greek" height={widths.length * step} aria-hidden="true" focusable="false">
      {widths.map((w, i) => (
        <rect
          key={i}
          y={i * step + (step - line) / 2}
          width={`${String(w)}%`}
          height={line}
          rx={line / 2}
        />
      ))}
    </svg>
  );
}

function Sheet({ className, children }: { className: string; children: ReactNode }) {
  return (
    <div className={`sheet ${className}`} aria-hidden="true">
      {children}
    </div>
  );
}

/** Decoration behind the demo: the first page of the paper the lesson quotes. */
export function AttentionSheet({ className = "" }: { className?: string }) {
  return (
    <Sheet className={className}>
      <p className="sheet-meta">arXiv:{ATTENTION_PAPER.id}</p>
      <p className="sheet-title">{ATTENTION_PAPER.title}</p>
      <p className="sheet-authors">{ATTENTION_PAPER.authors.slice(0, 4).join(" · ")}</p>
      <p className="sheet-head">Abstract</p>
      <Greek small widths={[100, 97, 99, 94, 100, 62]} />
      <svg className="sheet-figure" viewBox="0 0 200 128">
        {/* Two stacks of layers joined in the middle: the outline of the paper's model. */}
        <g fill="none" stroke="#1c1b1a" strokeWidth="1.4">
          <rect x="34" y="44" width="50" height="60" rx="5" />
          <rect x="116" y="24" width="50" height="80" rx="5" />
          <path d="M59 118v-14M141 118v-14M141 24V10M59 44V32h40v32h17" />
        </g>
        <g strokeWidth="1.4" stroke="#1c1b1a">
          <rect x="41" y="52" width="36" height="14" rx="3" fill="#e3e9e5" />
          <rect x="41" y="80" width="36" height="14" rx="3" fill="#f9dcc8" />
          <rect x="123" y="32" width="36" height="14" rx="3" fill="#e3e9e5" />
          <rect x="123" y="56" width="36" height="14" rx="3" fill="#f9dcc8" />
          <rect x="123" y="80" width="36" height="14" rx="3" fill="#f9dcc8" />
        </g>
      </svg>
      <Greek small widths={[100, 96, 100, 90, 98, 100, 44]} />
    </Sheet>
  );
}

/** Decoration behind the demo: a survey on the same map, about images cut into patches. */
export function VisionSheet({ className = "" }: { className?: string }) {
  return (
    <Sheet className={className}>
      <p className="sheet-meta">arXiv:2101.01169</p>
      <p className="sheet-title">Transformers in Vision: A Survey</p>
      <Greek small widths={[100, 97, 99, 58]} />
      <svg className="sheet-figure" viewBox="0 0 200 96">
        <g stroke="#1c1b1a" strokeWidth="1.2">
          {[0, 1, 2].flatMap((r) =>
            [0, 1, 2].map((c) => (
              <rect
                key={`${String(r)}${String(c)}`}
                x={12 + c * 22}
                y={16 + r * 22}
                width="18"
                height="18"
                rx="2"
                fill={r + c === 2 ? "#dcd5f7" : r === c ? "#f9dcc8" : "#f5f4f1"}
              />
            )),
          )}
          {[0, 1, 2, 3, 4].map((i) => (
            <rect
              key={i}
              x={122 + i * 14}
              y="38"
              width="10"
              height="18"
              rx="2"
              fill={i === 2 ? "#dcd5f7" : "#f5f4f1"}
            />
          ))}
          <path d="M84 47h26m-6-5 6 5-6 5" fill="none" />
        </g>
      </svg>
      <Greek small widths={[100, 94, 100, 97, 100, 88, 99, 36]} />
      <p className="sheet-head">References</p>
      <Greek small widths={[92, 84, 96, 70]} />
    </Sheet>
  );
}
