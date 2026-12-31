import { useQuery } from "@tanstack/react-query";
import { useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { createOwnKeyBuild, ownKeyOptionsQuery } from "../../api/queries";
import { isApiError, userMessage } from "../../api/errors";
import type { OwnKeyOptions } from "../../api/types";
import { Failure } from "../../components/ui/Failure";
import { PageContainer } from "../../components/ui/PageContainer";
import { useDocumentTitle } from "../../components/ui/useDocumentTitle";
import { buttonClass } from "../../design/classes";
import { count } from "../../lib/count";
import { TOPIC_MAX, validateTopic } from "../atlas/topicMatch";
import { rememberBuild } from "../build/buildSessions";
import { isJobId } from "../build/jobStatus";
import { readLastBuild, rememberLastBuild } from "./lastBuild";
import { dollars, parseMaximum } from "./money";

const FIELD =
  "h-11 w-full min-w-0 rounded-control border border-line bg-surface px-3 text-[16px] text-ink placeholder:text-muted";

/** `/make`: build a course on a new topic with one's own Anthropic key, on one's own account. */
export function MakeCourse() {
  useDocumentTitle("Make a course");
  const options = useQuery(ownKeyOptionsQuery());
  const [last] = useState(() => readLastBuild());
  return (
    <PageContainer>
      <div className="grid max-w-2xl gap-7">
        <header className="grid gap-3">
          <h1 className="font-display text-[32px] leading-tight font-semibold">
            Make a course with your own API key
          </h1>
          <p className="text-muted">
            NOVARA finds the papers on your topic, builds its map, and an AI model writes a
            beginner&rsquo;s course from them. The model runs on your Anthropic account, so you pay
            Anthropic for it. NOVARA charges nothing.
          </p>
          {last !== null && (
            <p className="text-sm">
              <Link to={`/make/${last.id}`} className="underline">
                Go to the last course you started: {last.topic}
              </Link>
            </p>
          )}
        </header>
        {options.data === undefined ? (
          options.error !== null && !options.isPending ? (
            <Failure error={options.error} onRetry={() => void options.refetch()} />
          ) : (
            <p role="status" className="text-muted">
              Checking whether courses can be made here…
            </p>
          )
        ) : !options.data.available ? (
          <Notice label="Not available">
            <p>{options.data.reason?.detail ?? "This is not available right now."}</p>
            <p>
              <Link to="/atlas" className="underline">
                See the courses that are ready
              </Link>
            </p>
          </Notice>
        ) : window.isSecureContext ? (
          <OrderForm options={options.data} />
        ) : (
          <Notice label="Connection not secure">
            <p>
              This page was not opened over a secure connection, so please do not enter a key here.
            </p>
          </Notice>
        )}
      </div>
    </PageContainer>
  );
}

function Notice({ label, children }: { label: string; children: ReactNode }) {
  return (
    <section
      role="status"
      aria-label={label}
      className="grid gap-2 rounded-card border border-warn/30 bg-warn-soft px-4 py-3"
    >
      {children}
    </section>
  );
}

/**
 * The key is read from its field once, when the form is sent, and the field is emptied as soon as
 * the server has taken it. It is never kept in state, a cache, the browser's storage or the
 * address.
 */
function OrderForm({ options }: { options: OwnKeyOptions }) {
  const id = useId();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const key = useRef<HTMLInputElement>(null);
  const [topic, setTopic] = useState(() => (params.get("topic") ?? "").slice(0, TOPIC_MAX));
  const [modelId, setModelId] = useState(options.recommended);
  const model = options.models.find((m) => m.id === modelId);
  const [typed, setTyped] = useState<string | null>(null);
  const maximum = typed ?? model?.default_usd.toFixed(2) ?? "";
  const [publicOk, setPublicOk] = useState(false);
  const again = params.get("again") === "1";
  const [startOver, setStartOver] = useState(again);
  const [problem, setProblem] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  async function send(event: FormEvent) {
    event.preventDefault();
    const input = validateTopic(topic);
    const maxUsd =
      model === undefined ? null : parseMaximum(maximum, model.min_usd, options.max_usd);
    const secret = key.current?.value.trim() ?? "";
    if (!input.ok) {
      setProblem(input.message);
    } else if (model === undefined || maxUsd === null) {
      setProblem(
        `Enter a maximum from ${dollars(model?.min_usd ?? 0)} to ${dollars(options.max_usd)}.`,
      );
    } else if (secret === "") {
      setProblem("Enter your Anthropic API key.");
    } else if (!publicOk) {
      setProblem("Please confirm that the course may be public.");
    } else {
      setProblem(null);
      setSending(true);
      try {
        const accepted = await createOwnKeyBuild({
          topic: input.topic,
          api_key: secret,
          model: model.id,
          max_usd: maxUsd,
          public_ok: true,
          start_over: startOver,
        });
        if (key.current !== null) key.current.value = "";
        if (!isJobId(accepted.build_id)) return;
        rememberBuild(accepted.build_id, { cancelToken: accepted.cancel_token, joined: false });
        rememberLastBuild({ id: accepted.build_id, topic: input.topic });
        void navigate(`/make/${accepted.build_id}`);
      } catch (error) {
        const field = isApiError(error) && error.code === "KEY_NOT_USABLE" ? "Key: " : "";
        setProblem(`${field}${userMessage(error)}`);
      } finally {
        setSending(false);
      }
    }
  }

  return (
    <form
      onSubmit={(event) => void send(event)}
      noValidate
      autoComplete="off"
      aria-label="Make a course"
      className="grid gap-6"
    >
      <div className="grid gap-1.5">
        <label htmlFor={`${id}-topic`} className="font-medium">
          Topic
        </label>
        <input
          id={`${id}-topic`}
          type="text"
          value={topic}
          maxLength={TOPIC_MAX}
          placeholder="For example, model merging"
          onChange={(event) => {
            setTopic(event.target.value);
          }}
          className={FIELD}
        />
      </div>

      <fieldset className="grid gap-2">
        <legend className="mb-1.5 font-medium">Who writes the lessons</legend>
        {[...options.models].reverse().map((m) => (
          <label
            key={m.id}
            className="grid cursor-pointer grid-cols-[auto_minmax(0,1fr)] gap-x-3 rounded-card border border-line bg-surface px-4 py-3"
          >
            <input
              type="radio"
              name={`${id}-model`}
              checked={m.id === modelId}
              onChange={() => {
                setModelId(m.id);
                setTyped(null);
              }}
              className="mt-1.5 accent-accent"
            />
            <span className="grid gap-0.5">
              <span className="font-medium">
                {m.name}: about {dollars(m.low_usd)} to {dollars(m.high_usd)}
              </span>
              <span className="text-sm text-muted">{m.note}</span>
            </span>
          </label>
        ))}
        <p className="text-sm text-muted">
          These are estimates for a new topic with ten lessons. A course takes about{" "}
          {options.minutes_low} to {options.minutes_high} minutes, and each lesson can be read as
          soon as it is ready.
          {options.ahead > 0 &&
            ` ${count(options.ahead, "build is", "builds are")} ahead of yours right now.`}
        </p>
      </fieldset>

      <div className="grid gap-1.5">
        <label htmlFor={`${id}-max`} className="font-medium">
          The most you want to spend, in US dollars
        </label>
        <input
          id={`${id}-max`}
          type="text"
          inputMode="decimal"
          value={maximum}
          aria-describedby={`${id}-max-note`}
          onChange={(event) => {
            setTyped(event.target.value);
          }}
          className={`${FIELD} max-w-40`}
        />
        <p id={`${id}-max-note`} className="text-sm text-muted">
          The build stops before a request that could go over this. Finished lessons are kept, and
          you can continue later without paying for them again.
        </p>
      </div>

      <div className="grid gap-1.5">
        <label htmlFor={`${id}-key`} className="font-medium">
          Your Anthropic API key
        </label>
        <input
          id={`${id}-key`}
          ref={key}
          type="password"
          autoComplete="off"
          spellCheck={false}
          maxLength={400}
          placeholder="sk-ant-…"
          aria-describedby={`${id}-key-note`}
          className={FIELD}
        />
        <div id={`${id}-key-note`} className="grid gap-1 text-sm text-muted">
          <p>
            The key is sent to this site&rsquo;s server and from there only to Anthropic. It is kept
            in the server&rsquo;s memory while your course is built, and is never saved.
          </p>
          <p>
            Safest: make a key just for this in the{" "}
            <a
              href="https://platform.claude.com/keys/api-keys"
              target="_blank"
              rel="noreferrer"
              className="underline"
            >
              Claude Console
            </a>
            , for one workspace, set to expire in a day, and delete it when the course is ready.
          </p>
        </div>
      </div>

      <div className="grid gap-3">
        <label className="grid cursor-pointer grid-cols-[auto_minmax(0,1fr)] gap-x-3">
          <input
            type="checkbox"
            checked={publicOk}
            onChange={(event) => {
              setPublicOk(event.target.checked);
            }}
            className="mt-1.5 accent-accent"
          />
          <span>
            I understand that the topic, its map and the course will be public: everyone who uses
            this site can read them.
          </span>
        </label>
        {again && (
          <label className="grid cursor-pointer grid-cols-[auto_minmax(0,1fr)] gap-x-3">
            <input
              type="checkbox"
              checked={startOver}
              onChange={(event) => {
                setStartOver(event.target.checked);
              }}
              className="mt-1.5 accent-accent"
            />
            <span>Write every lesson again from the start. This costs the full amount again.</span>
          </label>
        )}
      </div>

      {problem !== null && (
        <p role="alert" className="rounded-card border border-bad/30 bg-bad-soft px-4 py-3 text-sm">
          {problem}
        </p>
      )}
      <p>
        <button
          type="submit"
          disabled={sending}
          className={`${buttonClass("primary")} h-11 px-4 whitespace-normal`}
        >
          {sending ? "Starting…" : "Make this course"}
        </button>
      </p>
    </form>
  );
}
