import { ArrowUpRight } from "lucide-react";
import { Link } from "react-router";
import { DiscoveryArt } from "../illustrations/Topics";
import { ATLAS, TRANSFORMERS } from "../links";
import { Reveal } from "./Reveal";

export function FinalCTA() {
  return (
    <section className="section" aria-labelledby="final-title">
      <div className="final-sheet">
        <Reveal>
          <DiscoveryArt />
          <h2 id="final-title">Your next discovery starts here.</h2>
          <p className="actions">
            <Link className="btn btn-dark" to={ATLAS}>
              Start exploring NOVARA
              <ArrowUpRight aria-hidden="true" />
            </Link>
            <Link className="btn btn-light" to={TRANSFORMERS}>
              Explore Transformers
            </Link>
          </p>
        </Reveal>
      </div>
    </section>
  );
}
