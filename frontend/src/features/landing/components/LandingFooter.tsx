import { Link } from "react-router";
import { Mark } from "../illustrations/Marks";
import { ATLAS, RAG, TRANSFORMERS } from "../links";

export function LandingFooter() {
  return (
    <footer className="footer">
      <div className="footer-in">
        <div>
          <p className="footer-brand">
            <Mark /> NOVARA
          </p>
          <p>Research papers, made understandable.</p>
        </div>
        <nav aria-label="Footer">
          <ul>
            <li>
              <a href="#how">How it works</a>
            </li>
            <li>
              <a href="#explore">Explore</a>
            </li>
            <li>
              <a href="#faq">FAQ</a>
            </li>
          </ul>
          <ul>
            <li>
              <Link to={ATLAS}>All topics</Link>
            </li>
            <li>
              <Link to={TRANSFORMERS}>Transformers</Link>
            </li>
            <li>
              <Link to={RAG}>Retrieval-Augmented Generation</Link>
            </li>
          </ul>
        </nav>
        <p className="footer-note">Papers come from arXiv and belong to their authors.</p>
      </div>
    </footer>
  );
}
