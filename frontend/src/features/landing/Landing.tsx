import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, NavigationType, useNavigationType } from "react-router";
import { useDocumentTitle } from "../../components/ui/useDocumentTitle";
import { useMediaQuery } from "../../lib/useMediaQuery";
import { DEFAULT_LENS, EMPTY_PARAMS, workspaceHref } from "../workspace/workspaceUrl";
import { startFilm } from "./film";
import "./landing.css";
import { PAPERS, TERMS } from "./papers";
import { groupList } from "./patternScene";
import ring from "./ring.webp";

/** The topic the page is about: its papers, words and quote come from this stored landscape. */
const TRANSFORMERS = workspaceHref("transformers", DEFAULT_LENS, EMPTY_PARAMS);
const APP = "/atlas";

const GROUP_LIST = groupList();
const COUNT = `${String(PAPERS.length)} papers`;
const YEARS = PAPERS.map((p) => p.date.slice(0, 4)).sort();
const SPAN = `${YEARS[0] ?? ""}–${YEARS.at(-1) ?? ""}`;

/** NOVARA in capitals; the O is a separate circle, because the lens starts and ends there. */
function Letters() {
  return (
    <svg viewBox="0 0 624 100" fill="currentColor" aria-hidden="true" focusable="false">
      <path d="M0 0H30L64 56V0H92V100H62L28 44V100H0Z" />
      <path d="M200 0H236L254 48 272 0H308L271 100H237Z" />
      <path d="M302 100L339 0H373L410 100H374L356 52 338 100Z" />
      <path d="M420 0H474A32 32 0 0 1 486 61L508 100H474L456 66H449V100H420Z" />
      <path d="M516 100L553 0H587L624 100H588L570 52 552 100Z" />
      <circle cx="153" cy="50" r="45.5" />
    </svg>
  );
}

/**
 * The front page (`/`), outside the app shell: four scenes that go from the words of a field
 * to one of its papers read in plain language. The markup is complete without the film, which
 * only measures it and moves it with the scroll (film.ts). It asks the API for nothing.
 */
export function Landing() {
  const still = useMediaQuery("(prefers-reduced-motion: reduce)");
  // The film leaves its marks in element styles, so a changed preference starts a fresh page.
  return <Page key={still ? "still" : "moving"} still={still} />;
}

function Page({ still }: { still: boolean }) {
  useDocumentTitle(null);
  const root = useRef<HTMLDivElement>(null);
  const [arrivedByLink] = useState(useNavigationType() === NavigationType.Push);

  useEffect(() => {
    if (root.current === null) return;
    return startFilm(root.current, still);
  }, [still]);

  // Links keep the window's scroll position, and this page is far longer than any other: it
  // starts at the top when a link opens it, and so does the page that follows it.
  useLayoutEffect(() => {
    if (arrivedByLink) window.scrollTo(0, 0);
    return () => {
      window.scrollTo(0, 0);
    };
  }, [arrivedByLink]);

  return (
    <div className="landing" ref={root}>
      <header className="nav">
        <a href="#top">NOVARA</a>
        <Link to={APP}>Open the app</Link>
      </header>
      <div id="ring" aria-hidden="true">
        <img src={ring} alt="" />
      </div>
      {/* Drawn inside the lens; each word's button carries the same meaning in its name. */}
      <div id="mean" aria-hidden="true" />
      <main>
        <section id="top" aria-label="Research has its own language">
          <div className="pin">
            <div className="raw">
              <h1 className="mark">
                <span className="sr">NOVARA</span>
                <Letters />
              </h1>
              <div className="wall" id="wall">
                {TERMS.map(({ term, meaning }, i) => (
                  <button key={term} type="button" aria-label={`${term}: ${meaning}`}>
                    {`${term}${i < TERMS.length - 1 ? "," : "."}`}
                  </button>
                ))}
              </div>
              <p className="lead">
                Research has its own language. Hover over or tap a term and read what it means.
              </p>
              <p className="cta">
                <Link className="btn" to={TRANSFORMERS}>
                  Start reading
                </Link>
              </p>
            </div>
            <div className="clr">
              <h2 className="big">
                Up close,
                <br />
                it is simple
              </h2>
              <p className="lead">
                NOVARA explains every term before a lesson uses it, so you always know what you are
                looking at.
              </p>
            </div>
          </div>
        </section>

        <section id="papers" aria-label="Find the pattern">
          <div className="pin" id="field">
            <canvas id="pattern-canvas" aria-hidden="true" />
            <p className="lead" id="loose">
              {`${COUNT} on one topic, and no obvious place to start.`}
            </p>
            <h2 className="big" id="fp">
              <span>
                <b>Find the pattern</b>
              </span>
            </h2>
            <p className="count">{`${COUNT} · ${SPAN}`}</p>
            <ul className="sr" aria-label="The papers, by group">
              {GROUP_LIST.map((g) => (
                <li key={g.name}>
                  {g.name}: {g.titles.join("; ")}
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section id="focus" aria-label="From the paper to plain language">
          <div className="pin">
            <div className="scene" id="paper">
              <div className="label">
                <span>From the paper</span>
                <span>03 / 04</span>
              </div>
              <blockquote className="quote">
                <span>“quality also</span>
                <span>drops off with</span>
                <span>
                  <i>too many </i>
                  <b>
                    <em>heads</em>
                    <i>.”</i>
                  </b>
                </span>
              </blockquote>
              <p className="note">
                <cite>Attention Is All You Need</cite> · Vaswani et al., 2017
              </p>
            </div>
            <div className="scene" id="plain">
              <div className="label">
                <span>In plain language</span>
                <span>03 / 04</span>
              </div>
              <h2 className="answer">
                <span>
                  <b>More heads</b>
                </span>{" "}
                <span>
                  <b>didn’t always</b>
                </span>{" "}
                <span>
                  <b>mean better results.</b>
                </span>
              </h2>
              <p className="note">
                Each attention head can focus on different words at the same time. In this
                experiment, adding too many heads made the model perform worse.
              </p>
            </div>
          </div>
        </section>

        <section id="end" aria-label="Now you can read it">
          <div className="pin">
            <div className="raw">
              <div className="mark" aria-hidden="true">
                <Letters />
              </div>
              <h2 className="big" id="now">
                Now you
                <br />
                can read it
              </h2>
              <p className="cta">
                <Link className="btn" to={TRANSFORMERS}>
                  Open Transformers
                </Link>
              </p>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
