import { ArrowRight, ArrowUpRight } from "lucide-react";
import { Link } from "react-router";
import { HeadlineLens, HeadlinePaper } from "../illustrations/Marks";
import { ATLAS, TRANSFORMERS } from "../links";
import { HeroDemo } from "./HeroDemo";
import { AttentionSheet, VisionSheet } from "./PaperSheet";

/** One white sheet on the desk: what NOVARA does, and NOVARA doing it. */
export function LandingHero() {
  return (
    <section id="top" className="hero" aria-labelledby="landing-title">
      <div className="hero-sheet">
        <div className="hero-copy">
          <h1 id="landing-title">
            <span className="line">
              Research{" "}
              <span className="ink-orange">
                <HeadlinePaper />
                papers,
              </span>
            </span>{" "}
            <span className="line">
              made{" "}
              <span className="ink-violet">
                <HeadlineLens />
                understandable.
              </span>
            </span>
          </h1>
          <p className="lede">
            Explore complex machine learning topics through guided lessons, connected ideas and
            explanations grounded in real research papers.
          </p>
          <p className="actions">
            <Link className="btn btn-dark" to={ATLAS}>
              Explore NOVARA
              <ArrowUpRight aria-hidden="true" />
            </Link>
            <Link className="btn btn-light" to={TRANSFORMERS}>
              Try Transformers
              <ArrowRight aria-hidden="true" />
            </Link>
          </p>
        </div>
        <div className="scene">
          <AttentionSheet className="sheet-left" />
          <VisionSheet className="sheet-right" />
          <HeroDemo />
        </div>
      </div>
    </section>
  );
}
