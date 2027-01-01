import { Plus } from "lucide-react";
import { useId, useState } from "react";
import { Reveal } from "./Reveal";

const QUESTIONS: readonly { q: string; a: string }[] = [
  {
    q: "What is NOVARA?",
    a: "A place to understand machine learning research. For each topic it gathers real papers, shows how they relate and, where a course exists, teaches the ideas in short lessons that lead back to the papers.",
  },
  {
    q: "Do I need prior machine learning knowledge?",
    a: "No. Lessons begin with everyday language and explain each new term when it first appears. Later lessons go further, up to reading formulas and results in the original paper.",
  },
  {
    q: "Where do the papers come from?",
    a: "From arXiv, a public library of research papers. Our large topic maps hold 40 papers each. They are a selection, not everything published on a topic.",
  },
  {
    q: "How does NOVARA explain complex concepts?",
    a: "With worked examples, small diagrams and exercises, one idea at a time. AI writes the explanations. Quotes are checked word for word against the papers and calculations are done by a program, but no independent expert has reviewed the lessons.",
  },
  {
    q: "Can I access the original papers?",
    a: "Yes. Each paper links to its page on arXiv, where it is free to read.",
  },
  {
    q: "Can I create my own course?",
    a: "Only where a site has switched this on. You would use your own Anthropic API key and pay Anthropic for the writing. NOVARA charges nothing, and the finished course is public.",
  },
  {
    q: "Do I need an API key?",
    a: "Not to explore maps or read lessons, and you don’t need an account either. A key is only for having a new course written.",
  },
];

function Question({ q, a }: { q: string; a: string }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  return (
    <div className="faq-item" data-open={open || undefined}>
      <h3>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={id}
          onClick={() => {
            setOpen(!open);
          }}
        >
          {q}
          <Plus aria-hidden="true" />
        </button>
      </h3>
      <div id={id} className="faq-answer">
        <div>
          <p>{a}</p>
        </div>
      </div>
    </div>
  );
}

export function LandingFAQ() {
  return (
    <section id="faq" className="section wrap faq" aria-labelledby="faq-title">
      <Reveal className="head">
        <h2 id="faq-title">Questions, answered.</h2>
      </Reveal>
      <Reveal className="faq-list">
        {QUESTIONS.map((item) => (
          <Question key={item.q} {...item} />
        ))}
      </Reveal>
    </section>
  );
}
