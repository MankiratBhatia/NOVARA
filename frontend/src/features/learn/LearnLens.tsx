import { useQuery } from "@tanstack/react-query";
import type { ComponentProps } from "react";
import { Link } from "react-router";
import { journeysQuery } from "../../api/queries";
import { Failure } from "../../components/ui/Failure";
import { OwnKeyLink } from "../own-key/OwnKeyLink";
import { ConceptCourse } from "./ConceptCourse";
import { JourneyCourse } from "./journey/JourneyCourse";

/**
 * The Learn lens: the topic's beginner's course when it has one, else its concept course, built
 * from the papers' abstracts. A topic with both opens the beginner's course; the other stays
 * within reach at `?course=papers`.
 */
export function LearnLens(props: ComponentProps<typeof ConceptCourse>) {
  const { slug, params, href } = props;
  const journeys = useQuery(journeysQuery());
  if (journeys.data === undefined) {
    return journeys.error !== null && !journeys.isPending ? (
      <Failure error={journeys.error} onRetry={() => void journeys.refetch()} />
    ) : (
      <p role="status" className="text-muted">
        Loading the course…
      </p>
    );
  }
  if (!journeys.data.some((j) => j.slug === slug)) {
    return (
      <>
        <OwnKeyLink topic={slug.replaceAll("-", " ")}>
          Make a beginner&rsquo;s course on this topic with your own API key
        </OwnKeyLink>
        <ConceptCourse {...props} />
      </>
    );
  }
  if (params.course === null) return <JourneyCourse {...props} />;
  return (
    <>
      <p className="text-sm">
        <Link to={href({ course: null, lesson: null, level: null })}>
          Back to the beginner&rsquo;s course
        </Link>
      </p>
      <ConceptCourse {...props} />
    </>
  );
}
