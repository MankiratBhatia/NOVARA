import { lazy, Suspense } from "react";
import { Navigate, useLocation, type RouteObject } from "react-router";
import { Atlas } from "../features/atlas/Atlas";
import { BuildPage } from "../features/build/BuildPage";
import { StatusPage } from "../features/status/StatusPage";
import { MakeCourse } from "../features/own-key/MakeCourse";
import { OwnKeyBuildPage } from "../features/own-key/OwnKeyBuildPage";
import { Workspace } from "../features/workspace/Workspace";
import { AppShell } from "./AppShell";
import { RouteError } from "./RouteError";
import { NotFound } from "./pages/NotFound";

// Loaded on its own, so the app's pages never pay for the landing page and its styles.
const Landing = lazy(() =>
  import("../features/landing/Landing").then((m) => ({ default: m.Landing })),
);

/** The front page. Atlas addresses from before it existed (`/?topic=…`) still reach the Atlas. */
function FrontPage() {
  const { search } = useLocation();
  const params = new URLSearchParams(search);
  if (["topic", "sort", "problems"].some((name) => params.has(name))) {
    return <Navigate to={{ pathname: "/atlas", search }} replace />;
  }
  return (
    <Suspense fallback={null}>
      <Landing />
    </Suspense>
  );
}

/**
 * The route table, shared by the browser router and the tests' memory router.
 *
 * `/` is the landing page, outside the app shell; `/atlas` is the Atlas and `/build/:jobId` follows a build.
 * `/make` builds a course with the visitor's own key and `/make/:buildId` follows it. `/l/:slug/:lens?` is
 * the workspace; the lens and the `v`, `paper`, `concept`, `theme` and `year` parameters are
 * validated in features/workspace/workspaceUrl.ts. The inner pathless
 * route keeps the app bar on screen when a page fails; the root boundary is the last resort.
 */
export const routes: RouteObject[] = [
  { path: "/", element: <FrontPage />, errorElement: <RouteError /> },
  {
    element: <AppShell />,
    errorElement: <RouteError />,
    children: [
      {
        errorElement: <RouteError embedded />,
        children: [
          { path: "atlas", element: <Atlas /> },
          { path: "build/:jobId", element: <BuildPage /> },
          { path: "make", element: <MakeCourse /> },
          { path: "make/:buildId", element: <OwnKeyBuildPage /> },
          { path: "status", element: <StatusPage /> },
          { path: "l/:slug/:lens?", element: <Workspace /> },
          { path: "*", element: <NotFound /> },
        ],
      },
    ],
  },
];
