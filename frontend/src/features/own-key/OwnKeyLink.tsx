import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { ownKeyOptionsQuery } from "../../api/queries";

/** The way to build a course with one's own key; nothing where the site does not offer it. */
export function OwnKeyLink({ topic, children }: { topic: string; children: string }) {
  const options = useQuery(ownKeyOptionsQuery());
  if (options.data?.available !== true) return null;
  const query = topic.trim() === "" ? "" : `?topic=${encodeURIComponent(topic.trim())}`;
  return (
    <p className="text-sm">
      <Link to={`/make${query}`} className="underline">
        {children}
      </Link>
    </p>
  );
}
