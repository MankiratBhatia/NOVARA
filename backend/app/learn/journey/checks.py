"""What a program can say about teaching (`docs/TEACHING_METHOD_V2.md`, section 5).

`plan_faults` and `lesson_faults` return faults, each with its place and what to correct. Nothing
is repaired or removed here: the writer corrects, or the lesson is held back. A serious fault
always holds a lesson back.

These checks see order, completeness, numbers and quotes. They cannot tell whether an
explanation is true or clear: that is the review's and the owner's work.

Dependency rule: `app.learn.*` and the standard library.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from app.learn import spans
from app.learn.blocks import passage_text_problem, sentence_problem
from app.learn.compute import ComputeError
from app.learn.format3.expressions import (
    Declaration,
    ExpressionError,
    Symbols,
    parse_general,
    symbol_problems,
)
from app.learn.journey.calc import allowed_numbers, compute
from app.learn.journey.models import (
    NAMED_FUNCTIONS,
    Calculation,
    Concept,
    Diagram,
    Exercise,
    Formula,
    JourneyLesson,
    JourneyPlan,
    Paper,
    Part,
    teaching_texts,
)
from app.learn.verify import Detector, PassageFacts, claim_problem, copies_wording

MAX_NEW = {1: 4, 2: 3, 3: 4}  # new ideas in one lesson, by level
USE_SHARE = 2 / 3  # exercises that need the idea to be used
MIN_EXERCISES = 3
MAX_LESSONS = 12  # a model is asked for 8 to 10
REPEATS = 0.75  # share of a quote's content words already in the lesson

# Words of the field that a newcomer cannot be expected to know. One of them in a lesson, with
# no idea of the plan behind it, is an unexplained term.
JARGON = (
    "activation",
    "algorithmic complexity",
    "architecture",
    "autoregressive",
    "backpropagation",
    "baseline",
    "benchmark",
    "classifier",
    "corpus",
    "cross-attention",
    "decoder",
    "dimensionality",
    "embedding",
    "encoder",
    "epoch",
    "feed-forward",
    "fine-tuning",
    "gradient",
    "hidden state",
    "hyperparameter",
    "inference",
    "key vector",
    "latent",
    "layer",
    "logit",
    "loss function",
    "matrix",
    "multi-head",
    "neural network",
    "normalisation",
    "normalization",
    "optimiser",
    "optimizer",
    "parameter",
    "positional encoding",
    "pre-training",
    "query vector",
    "recurrent",
    "representation",
    "residual",
    "self-attention",
    "semantic",
    "softmax",
    "token",
    "vector",
    "weights",
)
VAGUE = re.compile(
    r"process(?:es)? the (?:information|data|input)|refin(?:es|ing) the (?:representation|meaning)"
    r"|helps? the model (?:to )?understand|captures? the (?:meaning|context|essence)"
    r"|plays? a (?:key|crucial|vital|important) role|makes? sense of",
    re.IGNORECASE,
)
INTERNAL = re.compile(
    r"stored source|reference passage|research passage|the brief|this block|not (?:been )?verified"
    r"|the checker|generation mode|supporting passage|\bNOVARA\b",
    re.IGNORECASE,
)
_PHASE_WORDS = frozenset({"use", "training", "preparation"})
_WORD = re.compile(r"[a-z]{4,}")
_DECIMAL = re.compile(r"\d+\.\d+")
_IMAGINED = re.compile(r"\b(?:suppose|imagine|pretend|made-up|invented)\b", re.IGNORECASE)
_SCORE = re.compile(r"\bscore\b", re.IGNORECASE)


@dataclass(frozen=True)
class Fault:
    where: str  # a block id, a lesson id, or "plan"
    rule: str
    message: str
    severity: Literal["serious", "minor"] = "serious"


# ---------------------------------------------------------------------------------- plan
def plan_faults(plan: JourneyPlan) -> list[Fault]:
    out: list[Fault] = []

    def fault(where: str, rule: str, message: str) -> None:
        out.append(Fault(where, rule, message))

    ids = [c.id for c in plan.concepts]
    known = set(ids)
    for kind, values in (
        ("concept", ids),
        ("component", [c.id for c in plan.components]),
        ("lesson", [x.id for x in plan.lessons]),
    ):
        for value in sorted({v for v in values if values.count(v) > 1}):
            fault(value, "duplicate", f"the {kind} id is used twice")
    taught = {c.id for c in plan.concepts if c.basics is not None}
    for concept in plan.concepts:
        for need in concept.needs:
            if need not in known:
                fault(concept.id, "unknown_concept", f"needs {need}, which is not in the plan")
            elif concept.basics is not None and need not in taught:
                fault(concept.id, "order", f"a basics idea needs {need}, taught later")
    last_level = 1
    explained: list[str] = []
    components = {c.id: c for c in plan.components}
    for lesson in plan.lessons:
        if lesson.level < last_level:
            fault(lesson.id, "level_order", "a lower level comes after a higher one")
        last_level = max(last_level, lesson.level)
        if len(lesson.teaches) > MAX_NEW[lesson.level]:
            fault(
                lesson.id,
                "too_many_ideas",
                f"teaches {len(lesson.teaches)} new ideas; at most {MAX_NEW[lesson.level]}. "
                "Make another lesson",
            )
        if lesson.level == 1 and lesson.math != "none":
            fault(lesson.id, "early_maths", "Level 1 has no mathematics")
        for used in lesson.uses:
            if used not in taught:
                fault(lesson.id, "order", f"uses {used} before it is taught")
        for new in lesson.teaches:
            if new not in known:
                fault(lesson.id, "unknown_concept", f"teaches {new}, which is not in the plan")
                continue
            if new in taught:
                fault(lesson.id, "taught_twice", f"{new} is already taught")
            for need in plan.concept(new).needs:
                # Ideas of one lesson are taught in the order listed.
                if need in known and need not in taught:
                    fault(lesson.id, "order", f"{new} needs {need}, which is not taught yet")
            taught.add(new)
        for part in lesson.components:
            if part not in components:
                fault(lesson.id, "unknown_component", f"{part} is not in the plan")
            elif components[part].concept not in lesson.teaches:
                fault(lesson.id, "component_idea", f"{part} belongs to an idea not taught here")
            explained.append(part)
    for concept in plan.concepts:
        if concept.id not in taught:
            fault(concept.id, "never_taught", "no lesson teaches this idea")
    for component in plan.components:
        if explained.count(component.id) != 1:
            fault(component.id, "component_lessons", "exactly one lesson explains each part")
    missing = {1, 2, 3} - {x.level for x in plan.lessons}
    for level in sorted(missing):
        fault("plan", "missing_level", f"the journey has no Level {level} lesson")
    return out


def sheet_faults(
    plan: JourneyPlan, basics: Sequence[Concept], passages: Collection[str]
) -> list[Fault]:
    """What a plan claims about its planning sheet. An idea marked as taught by a basics lesson
    is taught nowhere else, so a lesson that does not teach it would leave a hole."""
    out: list[Fault] = []
    offered: dict[str, set[str]] = {}
    for given in basics:
        names = offered.setdefault(given.basics or "", set())
        names.update(n.casefold() for n in given.names)
    for concept in plan.concepts:
        if concept.basics is None:
            continue
        if not {n.casefold() for n in concept.names} & offered.get(concept.basics, set()):
            message = f"no basics lesson {concept.basics} teaches it; plan a lesson for it"
            out.append(Fault(concept.id, "unknown_basics", message))
    for lesson in plan.lessons:
        for name in lesson.passages:
            if name not in passages:
                message = f"{name} is not a passage of the sheet"
                out.append(Fault(lesson.id, "unknown_passage", message))
    if len(plan.lessons) > MAX_LESSONS:
        message = f"{len(plan.lessons)} lessons; plan 8 to 10, and leave out what is not essential"
        out.append(Fault(plan.topic, "too_many_lessons", message))
    example = plan.running_example
    if _DECIMAL.search(f"{example.situation} {example.input} {example.result}"):
        # Level 1 follows the example and may calculate nothing: it could neither show the
        # result, which no program computed, nor leave it out without puzzling the reader.
        message = "tell the running example in words, without decimals; lessons bring small numbers"
        out.append(Fault("running_example", "numeric_example", message))
    return out


# --------------------------------------------------------------------------------- terms
@lru_cache(maxsize=4096)
def _term(name: str) -> re.Pattern[str]:
    """The term as a whole phrase, singular or plural, in any case; hyphens as spaces."""
    words = [re.escape(w) for w in re.split(r"[\s-]+", name.strip()) if w]
    last = words[-1]
    if last.endswith("y"):
        words[-1] = rf"{last[:-1]}(?:y|ies)"
    elif not last.endswith("s"):
        words[-1] = rf"{last}(?:s|es)?"
    phrase = r"[\s-]+".join(words)
    return re.compile(rf"(?<![^\W_]){phrase}(?![^\W_])", re.IGNORECASE)


def mentions(name: str, text: str) -> bool:
    return bool(_term(name).search(text))


def _without(text: str, names: Iterable[str]) -> str:
    """The text without the plan's own terms: "attention weights" is no use of "weights"."""
    for name in sorted(names, key=len, reverse=True):  # "attention weight" before "attention"
        text = _term(name).sub(" ", text)
    return text


def _uses(name: str, text: str, known: Iterable[str]) -> bool:
    """The text uses the term, and not only inside a longer term the learner knows. The words
    every lesson has to say (rule 5 of the lesson prompt) are never a later lesson's term."""
    if name.casefold() in _PHASE_WORDS:
        return False
    return mentions(name, _without(text, [k for k in known if mentions(name, k)]))


def _used(concept: Concept, texts: Sequence[str], known: Sequence[str]) -> str | None:
    """The idea as the texts name it, or None. Its other names are quoted: a writer told only
    "uses logit" looks in vain for the "raw score" that means it."""
    found = [n for n in concept.names if any(_uses(n, t, known) for t in texts)]
    if not found:
        return None
    if found == [concept.label]:
        return concept.label
    return f"{' and '.join(f'“{n}”' for n in found)} (the idea {concept.label})"


def _covered(word: str, names: Iterable[str]) -> bool:
    return any(mentions(word, name) or mentions(name, word) for name in names)


# -------------------------------------------------------------------------------- lesson
def lesson_faults(
    plan: JourneyPlan,
    lesson: JourneyLesson,
    *,
    passages: Mapping[str, PassageFacts],
    detector: Detector,
) -> list[Fault]:
    """`passages` are the brief's, by reference; `detector` knows the topic's paper names."""
    planned = plan.lesson(lesson.id)
    out: list[Fault] = []

    def fault(where: str, rule: str, message: str, *, minor: bool = False) -> None:
        out.append(Fault(where, rule, message, "minor" if minor else "serious"))

    _check_terms(plan, lesson, fault)
    _check_texts(lesson, passages, detector, fault)
    _check_numbers(plan, lesson, fault)

    parts = {b.component: b for b in lesson.blocks if isinstance(b, Part)}
    phases = {c.id: c.phase for c in plan.components}
    for wanted in planned.components:
        if wanted not in parts:
            fault(lesson.id, "part_missing", f"no part block explains {wanted}")
        elif parts[wanted].phase != phases[wanted]:
            fault(parts[wanted].id, "phase", f"the plan says {wanted} is for {phases[wanted]}")
    if planned.numbers and not any(isinstance(b, Calculation) for b in lesson.blocks):
        fault(lesson.id, "calculation_missing", f"needs a calculation: {planned.numbers}")
    seen_visual = any(
        isinstance(b, Diagram) or (isinstance(b, Calculation) and b.view != "table")
        for b in lesson.blocks
    )
    if planned.visual and not seen_visual:
        fault(lesson.id, "visual_missing", f"needs a visual: {planned.visual}")
    formulas = [b for b in lesson.blocks if isinstance(b, Formula)]
    if planned.math == "formula" and not formulas:
        fault(lesson.id, "formula_missing", "the plan asks for the formula")
    for early in formulas if planned.math != "formula" else []:
        fault(early.id, "early_maths", "this lesson has no formulas")

    exercises = [b for b in lesson.blocks if isinstance(b, Exercise)]
    if len(exercises) < MIN_EXERCISES:
        fault(lesson.id, "few_exercises", f"needs at least {MIN_EXERCISES} exercises")
    using = sum(e.type != "explain" for e in exercises)
    if exercises and using / len(exercises) < USE_SHARE:
        fault(lesson.id, "memory_questions", "two thirds of the exercises must use the idea")
    papers = [b for b in lesson.blocks if isinstance(b, Paper)]
    if planned.level == 3 and papers and all(e.type != "read_the_paper" for e in exercises):
        fault(lesson.id, "no_paper_question", "ask the learner to interpret a quote")
    for block in papers:
        _check_paper(lesson, block, passages, detector, fault)
    return out


def _check_terms(plan: JourneyPlan, lesson: JourneyLesson, fault: Callable[..., None]) -> None:
    planned = plan.lesson(lesson.id)
    declared = {t.concept: t for t in lesson.terms}
    for concept_id in planned.teaches:
        if concept_id not in declared:
            fault(
                lesson.id, "idea_missing", f"the lesson does not say where it teaches {concept_id}"
            )
    for concept_id in declared:
        if concept_id not in planned.teaches:
            fault(lesson.id, "extra_idea", f"{concept_id} is not one of this lesson's ideas")
    order = {b.id: n for n, b in enumerate(lesson.blocks)}
    texts = [list(teaching_texts(b)) for b in lesson.blocks]
    known = [n for c in plan.taught_before(lesson.id) for n in c.names]
    new = {c: plan.concept(c) for c in planned.teaches if c in declared}
    for concept_id, concept in new.items():
        taught_at = order[declared[concept_id].block]
        if not any(mentions(n, t) for n in concept.names for t in texts[taught_at]):
            fault(
                declared[concept_id].block,
                "idea_not_named",
                f"said to teach {concept.label}, but never names it",
            )
        for index in range(taught_at):
            if used := _used(concept, texts[index], known):
                fault(
                    lesson.blocks[index].id,
                    "term_too_early",
                    f"uses {used} before {declared[concept_id].block} explains it",
                )
    here = known + [n for c in new.values() for n in c.names]
    for later in plan.not_yet(lesson.id):
        for index, block in enumerate(lesson.blocks):
            if used := _used(later, texts[index], here):
                fault(block.id, "taught_later", f"uses {used}, which a later lesson teaches")
    planned_names = [n for c in plan.concepts for n in c.names]
    for word in JARGON:
        if _covered(word, planned_names):
            continue  # an idea of the plan: handled above
        for index, block in enumerate(lesson.blocks):
            if any(mentions(word, _without(t, planned_names)) for t in texts[index]):
                fault(block.id, "unexplained_term", f"uses “{word}”, which nothing explains")


def _computed_numbers(lesson: JourneyLesson) -> list[float]:
    out: list[float] = []
    for block in lesson.blocks:
        if isinstance(block, Calculation):
            try:
                out += allowed_numbers(block, compute(block))
            except ComputeError:
                continue  # reported by `_check_numbers`
    return out


def _given_numbers(plan: JourneyPlan) -> list[float]:
    """The decimals the running example starts from: a lesson is told to use them as they are.
    Its result is not among them: a result has to be calculated."""
    example = plan.running_example
    found = _DECIMAL.findall(f"{example.situation} {example.input}")
    return [float(spans.number_key(token)) for token in found]


def _is_computed(token: str, allowed: Sequence[float]) -> bool:
    key = spans.number_key(token)
    tolerance = 0.5 * 10.0 ** -len(key.partition(".")[2]) + 1e-9 if "." in key else 1e-9
    return any(abs(float(key) - v) <= tolerance for v in allowed)


def _research_in(text: str, detector: Detector, allowed: Sequence[float]) -> bool:
    """A finding, year or name of the papers. "a score of 3" is no finding when 3 is a number
    of the lesson's own calculations; names are still looked for. Nor is "imagine the network
    gives it the score 2": there the word "score" alone does not make a number a finding."""
    item = detector.research_item(text)
    if item == 5 and _IMAGINED.search(text):
        named = detector.research_item(text, code=True)
        titled = any(p.search(text) for p in detector.papers)
        if named is None and not titled:
            item = detector.research_item(_SCORE.sub("value", text))
    if item in (3, 4, 5) and all(_is_computed(t, allowed) for t in spans.number_tokens(text)):
        item = detector.research_item(text, code=True)
    return item is not None


def _check_texts(
    lesson: JourneyLesson,
    passages: Mapping[str, PassageFacts],
    detector: Detector,
    fault: Callable[..., None],
) -> None:
    stored = [p.text for p in passages.values()]
    allowed = _computed_numbers(lesson)
    if sentence_problem(lesson.title):
        fault(lesson.id, "plain_text", "the title is not plain text")
    for block in lesson.blocks:
        for text in teaching_texts(block):
            shown = f"“{text[:80]}”"
            problem = sentence_problem(text)
            if problem:
                fault(block.id, "plain_text", f"{shown}: {problem}")
            if INTERNAL.search(text):
                fault(block.id, "internal_message", f"{shown} talks about how lessons are made")
            if VAGUE.search(text):
                fault(block.id, "vague", f"{shown}: say what changes and why", minor=True)
            if _research_in(text, detector, allowed):
                fault(block.id, "research_in_teaching", f"{shown} belongs in a paper block")
            if copies_wording(text, stored):
                fault(block.id, "copied_wording", f"{shown} copies a paper's words")


def _check_numbers(plan: JourneyPlan, lesson: JourneyLesson, fault: Callable[..., None]) -> None:
    for block in lesson.blocks:
        if isinstance(block, Calculation):
            try:
                compute(block)
            except ComputeError as exc:
                fault(block.id, "calculation", str(exc))
        elif isinstance(block, Formula):
            _check_formula(block, fault)
    # Whole numbers are ordinary counting, however written; another decimal is a result and must
    # be a computed one, unless the running example starts from it.
    allowed = [0.0, 1.0, *_given_numbers(plan), *_computed_numbers(lesson)]
    for block in lesson.blocks:
        for text in teaching_texts(block):
            for token in _DECIMAL.findall(text):
                if not _is_computed(token, allowed):
                    fault(block.id, "uncomputed_number", f"{token} is in no calculation")


def _check_formula(block: Formula, fault: Callable[..., None]) -> None:
    try:
        statement = parse_general(block.expression)
        symbols = Symbols(
            {
                s.symbol: Declaration(
                    "function"
                    if re.search(rf"\b{re.escape(s.symbol)}\(", block.expression)
                    else "scalar"
                )
                for s in block.symbols
                if s.symbol not in NAMED_FUNCTIONS
            }
        )
        for problem in symbol_problems(statement, symbols):
            fault(block.id, "unexplained_symbol", problem.replace("`", ""))
    except ExpressionError as exc:
        fault(block.id, "formula", f"cannot be read: {exc}".replace("`", ""))


def _content(texts: Iterable[str]) -> set[str]:
    return {w for t in texts for w in _WORD.findall(t.lower())}


def _check_paper(
    lesson: JourneyLesson,
    block: Paper,
    passages: Mapping[str, PassageFacts],
    detector: Detector,
    fault: Callable[..., None],
) -> None:
    source = passages.get(block.source)
    if source is None:
        fault(block.id, "unknown_source", f"{block.source} is not one of the lesson's passages")
        return
    quote = spans.normalise_ws(block.quote)
    if spans.locate_quote(quote, source.text, whole_sentences=True) is None:
        fault(block.id, "quote", "the quote is not whole sentences copied exactly")
    if not spans.quote_length_ok(quote) or passage_text_problem(quote):
        fault(block.id, "quote", "the quote is too long or not plain text")
    for text in block.says:
        rule = claim_problem(text, quote, None, detector)
        if sentence_problem(text) or rule:
            fault(block.id, "says", f"“{text[:80]}” goes beyond the quote ({rule or 'plain text'})")
    if block.limits is not None:
        rule = claim_problem(block.limits, source.text, None, detector)
        if sentence_problem(block.limits) or rule:
            fault(block.id, "limits", f"goes beyond the passage ({rule or 'plain text'})")
    before: Sequence[str] = [
        t
        for b in lesson.blocks[: [b.id for b in lesson.blocks].index(block.id)]
        for t in teaching_texts(b)
    ]
    words = _content([quote])
    if words and len(words & _content(before)) / len(words) >= REPEATS:
        fault(block.id, "quote_repeats", "the quote only repeats the lesson", minor=True)
