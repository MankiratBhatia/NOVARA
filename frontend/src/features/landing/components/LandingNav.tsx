import { ArrowUpRight, Menu, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { Mark } from "../illustrations/Marks";
import { ATLAS } from "../links";

const LINKS = [
  { href: "#how", label: "How it works" },
  { href: "#explore", label: "Explore" },
  { href: "#faq", label: "FAQ" },
] as const;

const COMPACT_AFTER = 48;

function useCompact(): boolean {
  const [compact, setCompact] = useState(() => window.scrollY > COMPACT_AFTER);
  useEffect(() => {
    const read = () => {
      setCompact(window.scrollY > COMPACT_AFTER);
    };
    window.addEventListener("scroll", read, { passive: true });
    return () => {
      window.removeEventListener("scroll", read);
    };
  }, []);
  return compact;
}

/** The dark pill over the page. Scrolled, it draws in; its links stay within reach. */
export function LandingNav() {
  const compact = useCompact();
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      toggle.current?.focus();
    };
    const onPointer = (event: PointerEvent) => {
      if (!(event.target instanceof Node && root.current?.contains(event.target))) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
    };
  }, [open]);

  return (
    <header className="nav" ref={root} data-compact={compact || undefined}>
      <nav aria-label="Main" className="nav-pill">
        <a className="nav-brand" href="#top">
          <Mark />
          NOVARA
        </a>
        <ul className="nav-links">
          {LINKS.map((l) => (
            <li key={l.href}>
              <a href={l.href}>{l.label}</a>
            </li>
          ))}
        </ul>
        <Link className="nav-open" to={ATLAS}>
          Open NOVARA
          <ArrowUpRight aria-hidden="true" />
        </Link>
        <button
          ref={toggle}
          type="button"
          className="nav-toggle"
          aria-label={open ? "Close the menu" : "Open the menu"}
          aria-expanded={open}
          aria-controls="landing-menu"
          onClick={() => {
            setOpen(!open);
          }}
        >
          {open ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
        </button>
      </nav>
      <nav id="landing-menu" aria-label="Sections" className="nav-menu" hidden={!open}>
        <ul>
          {LINKS.map((l) => (
            <li key={l.href}>
              <a
                href={l.href}
                onClick={() => {
                  setOpen(false);
                }}
              >
                {l.label}
              </a>
            </li>
          ))}
        </ul>
      </nav>
    </header>
  );
}
