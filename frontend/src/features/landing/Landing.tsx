import { useEffect, useLayoutEffect, useState } from "react";
import { NavigationType, useNavigationType } from "react-router";
import { useDocumentTitle } from "../../components/ui/useDocumentTitle";
import { FinalCTA } from "./components/FinalCTA";
import { HowItWorks } from "./components/HowItWorks";
import { LandingFAQ } from "./components/LandingFAQ";
import { LandingFooter } from "./components/LandingFooter";
import { LandingHero } from "./components/LandingHero";
import { LandingNav } from "./components/LandingNav";
import { PaperToLesson } from "./components/PaperToLesson";
import { ResearchMap } from "./components/ResearchMap";
import { SourceEvidence } from "./components/SourceEvidence";
import { TopicShowcase } from "./components/TopicShowcase";
import "./styles/tokens.css";
import "./styles/landing.css";

const toTop = () => {
  window.scrollTo({ top: 0, left: 0, behavior: "instant" });
};

/**
 * The front page (`/`), outside the app shell, with its own light look in both themes. Every
 * fact on it is stored with the page (data/), so it asks the API for nothing.
 */
export function Landing() {
  useDocumentTitle(null);
  const [arrivedByLink] = useState(useNavigationType() === NavigationType.Push);

  // Links keep the window's scroll position, and this page is far longer than any other: it
  // starts at the top when a link opens it, and so does the page that follows it.
  useLayoutEffect(() => {
    if (arrivedByLink) toTop();
    return toTop;
  }, [arrivedByLink]);

  // The page loads on its own, after the browser has looked for the address's section.
  useEffect(() => {
    const { hash } = window.location;
    if (hash.length > 1) document.getElementById(hash.slice(1))?.scrollIntoView();
  }, []);

  return (
    <div className="landing">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <LandingNav />
      <main id="main" tabIndex={-1}>
        <LandingHero />
        <PaperToLesson />
        <HowItWorks />
        <ResearchMap />
        <TopicShowcase />
        <SourceEvidence />
        <LandingFAQ />
        <FinalCTA />
      </main>
      <LandingFooter />
    </div>
  );
}
