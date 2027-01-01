import { ArrowRight } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { TOPICS } from "../data/topics";
import { DiffusionArt, RagArt, TransformersArt } from "../illustrations/Topics";
import { learnHref, mapHref } from "../links";
import { Reveal } from "./Reveal";

const ART: Readonly<Record<string, ReactNode>> = {
  transformers: <TransformersArt />,
  rag: <RagArt />,
  "diffusion-models": <DiffusionArt />,
};

/** Only topics that are ready to open. */
export function TopicShowcase() {
  return (
    <section className="section wrap" aria-labelledby="topics-title">
      <Reveal className="head">
        <h2 id="topics-title">What would you like to understand?</h2>
      </Reveal>
      <ul className="topics">
        {TOPICS.map((t, i) => (
          <li key={t.slug} className={`topic topic-${t.slug}`}>
            <Reveal className="topic-in" order={i === 1 ? 1 : 0}>
              <div className="topic-art">{ART[t.slug]}</div>
              <div className="topic-copy">
                <h3>
                  <Link to={t.lessons > 0 ? learnHref(t.slug) : mapHref(t.slug)}>{t.name}</Link>
                </h3>
                <p>{t.about}</p>
                <p className="topic-foot">
                  <span className="num">
                    {t.lessons > 0 && `${String(t.lessons)} lessons · `}
                    {t.papers} papers
                  </span>
                  <span className="topic-go" aria-hidden="true">
                    {t.lessons > 0 ? "Start learning" : "Open the map"}
                    <ArrowRight />
                  </span>
                </p>
              </div>
            </Reveal>
          </li>
        ))}
      </ul>
    </section>
  );
}
