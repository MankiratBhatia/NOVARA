/** One drawing per topic, in one hand: ink lines, warm paper, one accent. */

const WORDS = [34, 62, 44, 72, 30, 52];

/** Transformers: words in a row, one of them reaching for all the others. */
export function TransformersArt() {
  const at = WORDS.map((w, i) => {
    const x = 26 + WORDS.slice(0, i).reduce((sum, v) => sum + v + 12, 0);
    return { x, w, mid: x + w / 2 };
  });
  const from = at[4]?.mid ?? 0;
  const weight = [1.5, 5, 1.5, 9, 0, 2.5];
  return (
    <svg viewBox="0 0 400 220" aria-hidden="true" focusable="false">
      {at.map((b, i) =>
        i === 4 ? null : (
          <path
            key={i}
            d={`M${String(from)} 146C${String(from)} ${String(138 - Math.abs(from - b.mid) * 0.5)} ${String(b.mid)} ${String(138 - Math.abs(from - b.mid) * 0.5)} ${String(b.mid)} 146`}
            fill="none"
            stroke={i === 3 ? "#d9682b" : "#e9a982"}
            strokeWidth={weight[i]}
            strokeLinecap="round"
          />
        ),
      )}
      {at.map((b, i) => (
        <rect
          key={i}
          x={b.x}
          y="150"
          width={b.w}
          height="26"
          rx="6"
          fill={i === 4 ? "#1c1b1a" : i === 3 ? "#d9682b" : "#fff"}
          stroke="#1c1b1a"
          strokeWidth="1.6"
        />
      ))}
    </svg>
  );
}

/** Retrieval: a question's lens over a row of files, one passage pulled out and marked. */
export function RagArt() {
  return (
    <svg viewBox="0 0 400 220" aria-hidden="true" focusable="false">
      <g stroke="#1c1b1a" strokeWidth="1.6" strokeLinejoin="round">
        {[0, 1, 2, 3, 4, 5, 6].map((i) => (
          <g key={i} transform={i === 3 ? "translate(0 -46)" : undefined}>
            <path
              d={`M${String(66 + i * 36)} 196V${String(96 - (i % 3) * 7)}h30V196z`}
              fill={i === 3 ? "#fff" : i % 2 ? "#e9e5fa" : "#fff"}
            />
            <path d={`M${String(73 + i * 36)} ${String(110 - (i % 3) * 7)}h16`} stroke="#a9a59c" />
          </g>
        ))}
      </g>
      <rect
        x="50"
        y="160"
        width="300"
        height="42"
        rx="6"
        fill="#6b58d3"
        stroke="#1c1b1a"
        strokeWidth="1.6"
      />
      <rect x="164" y="172" width="72" height="18" rx="4" fill="#fff" />
      <path d="M174 181h52" stroke="#6b58d3" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M214 92l22 22" stroke="#1c1b1a" strokeWidth="8" strokeLinecap="round" />
      <circle cx="192" cy="70" r="31" fill="#f1eefc" stroke="#1c1b1a" strokeWidth="2.4" />
      <path d="M176 62h32M176 79h22" stroke="#a9a59c" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M176 70.500h32" stroke="#6b58d3" strokeWidth="3.6" strokeLinecap="round" />
    </svg>
  );
}

/** A small, repeatable scatter: the same picture every time. */
const noise = (i: number) => ((Math.sin(i * 127.1) * 43758.5453) % 1) * 9;

/** Diffusion: the same dots, from scattered to a shape, in four steps. */
export function DiffusionArt() {
  const ring = Array.from({ length: 26 }, (_, i) => {
    const a = (i / 26) * Math.PI * 2;
    return { x: Math.cos(a) * 34, y: Math.sin(a) * 34 };
  });
  const core = Array.from({ length: 10 }, (_, i) => {
    const a = (i / 10) * Math.PI * 2;
    return { x: Math.cos(a) * 15, y: Math.sin(a) * 15 };
  });
  return (
    <svg viewBox="0 0 560 130" aria-hidden="true" focusable="false">
      <path
        d="M122 65h26M264 65h26M406 65h26"
        stroke="#a9a59c"
        strokeWidth="1.6"
        strokeDasharray="3 5"
        strokeLinecap="round"
      />
      {[4.2, 2.3, 0.9, 0].map((spread, s) => (
        <g
          key={spread}
          transform={`translate(${String(65 + s * 142)} 65)`}
          fill={s === 3 ? "#527567" : "#8ba497"}
        >
          {[...ring, ...core].map((p, i) => (
            <circle
              key={i}
              cx={Math.max(-47, Math.min(47, p.x + noise(i + 1) * spread)).toFixed(1)}
              cy={Math.max(-47, Math.min(47, p.y + noise(i + 90) * spread)).toFixed(1)}
              r="3.1"
            />
          ))}
        </g>
      ))}
    </svg>
  );
}

/** The closing picture: threads from three papers running through one lens. */
export function DiscoveryArt() {
  return (
    <svg className="discovery" viewBox="0 0 560 210" aria-hidden="true" focusable="false">
      <g fill="none" strokeWidth="2.2" strokeLinecap="round">
        <path d="M74 104C150 104 180 86 280 96" stroke="#d9682b" />
        <path d="M486 96C410 96 380 110 280 96" stroke="#527567" />
        <path d="M142 168C190 176 226 130 280 96" stroke="#6b58d3" />
        <path d="M428 170C380 176 334 130 280 96" stroke="#1c1b1a" strokeDasharray="2 7" />
      </g>
      {[
        { x: 30, y: 58, r: -9, c: "#d9682b" },
        { x: 104, y: 124, r: 6, c: "#6b58d3" },
        { x: 462, y: 50, r: 8, c: "#527567" },
        { x: 398, y: 126, r: -5, c: "#1c1b1a" },
      ].map((p) => (
        <g
          key={p.x}
          transform={`translate(${String(p.x)} ${String(p.y)}) rotate(${String(p.r)} 28 36)`}
        >
          <rect width="56" height="72" rx="4" fill="#fff" stroke="#1c1b1a" strokeWidth="1.6" />
          <path d="M9 13h24" stroke={p.c} strokeWidth="3.4" strokeLinecap="round" />
          <path
            d="M9 25h38M9 33h32M9 41h38M9 49h26M9 57h34"
            stroke="#cfcbc2"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
        </g>
      ))}
      <path d="M318 134l34 36" stroke="#1c1b1a" strokeWidth="13" strokeLinecap="round" />
      <circle cx="280" cy="94" r="58" fill="#fff" stroke="#1c1b1a" strokeWidth="3" />
      <circle cx="280" cy="94" r="50" fill="#f5f4f1" stroke="#e6e4df" strokeWidth="1.6" />
      <path
        d="M280 58l4.8 31.200L316 94l-31.2 4.800L280 130l-4.8-31.200L244 94l31.2-4.800z"
        fill="#d9682b"
      />
    </svg>
  );
}
