/** NOVARA's mark: a star under a lens. The app's own icon in the colours of this page. */
export function Mark({ className = "mark" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 28 28" aria-hidden="true" focusable="false">
      <circle cx="14" cy="14" r="11.4" fill="none" stroke="currentColor" strokeWidth="1.6" />
      <circle cx="14" cy="14" r="6.6" fill="none" stroke="currentColor" opacity=".45" />
      <path
        className="mark-star"
        d="M14 2.5L15.6 12.4 25.5 14 15.6 15.6 14 25.5 12.4 15.6 2.5 14 12.4 12.4z"
      />
    </svg>
  );
}

/** The page in the headline: a tilted paper with a title, a figure and one marked line. */
export function HeadlinePaper() {
  return (
    <svg className="glyph glyph-paper" viewBox="0 0 64 72" aria-hidden="true" focusable="false">
      <g transform="rotate(-6 32 36)">
        <path d="M13 9h30l11 11v45H13z" fill="#dcd8cf" transform="translate(2.5 2.5)" />
        <path
          d="M12 6h30l11 11v46H12z"
          fill="#fff"
          stroke="#1c1b1a"
          strokeWidth="2"
          strokeLinejoin="round"
        />
        <path
          d="M42 6v11h11"
          fill="#f5f4f1"
          stroke="#1c1b1a"
          strokeWidth="2"
          strokeLinejoin="round"
        />
        <path d="M18.5 15h16" stroke="#1c1b1a" strokeWidth="3.2" strokeLinecap="round" />
        <path d="M18.5 22h11" stroke="#a9a59c" strokeWidth="2" strokeLinecap="round" />
        <rect x="17" y="27.6" width="31" height="6.8" rx="1.6" fill="#f6c9a8" />
        <path d="M19.5 31h26" stroke="#d9682b" strokeWidth="2.2" strokeLinecap="round" />
        <path
          d="M18.5 40h12M18.5 45.5h12M18.5 51h12M18.5 56.5h8"
          stroke="#a9a59c"
          strokeWidth="2"
          strokeLinecap="round"
        />
        <path d="M35 57V41M35 57h13" stroke="#1c1b1a" strokeWidth="1.8" strokeLinecap="round" />
        <path
          d="M37 53c3-1 4-9 10-11"
          fill="none"
          stroke="#d9682b"
          strokeWidth="2.4"
          strokeLinecap="round"
        />
      </g>
    </svg>
  );
}

/** The lens in the headline: small print outside the glass, one clear letter inside. */
export function HeadlineLens() {
  return (
    <svg className="glyph glyph-lens" viewBox="0 0 76 72" aria-hidden="true" focusable="false">
      <path d="M50 47l16 16" stroke="#1c1b1a" strokeWidth="9" strokeLinecap="round" />
      <path d="M52.5 49.5l13 13" stroke="#6b58d3" strokeWidth="4" strokeLinecap="round" />
      <circle cx="32" cy="30" r="25" fill="#f1eefc" stroke="#1c1b1a" strokeWidth="2.6" />
      <circle
        cx="32"
        cy="30"
        r="20.5"
        fill="none"
        stroke="#6b58d3"
        strokeWidth="1.4"
        opacity=".5"
      />
      <path
        d="M24.4 26.2c1-4 4-6 7.7-6 5 0 7.4 2.7 7.4 7.600v9.400c0 2 .6 2.9 2.5 2.900M39.5 29.400c-9 .3-15.8 1.8-15.8 7 0 3 2.2 4.9 5.7 4.9 4.4 0 8.6-2.6 10.1-6.7"
        fill="none"
        stroke="#6b58d3"
        strokeWidth="4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M14 22c2-5 6-9 11-10.6"
        fill="none"
        stroke="#fff"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
    </svg>
  );
}
