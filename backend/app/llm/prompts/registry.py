"""Prompt versions and their text (plan section 10.2).

The prompt version is part of the insight cache key, so a prompt's text must never change
under an existing version: cached insights would then claim to come from text that was
never sent. Each version is pinned to the sha256 of its file, and loading refuses a file
that does not match. To change a prompt, add a new file and version (`extract_v2`), and
leave the old one alone.

Dependency rule: may import only `app.llm.*` and `app.config`.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.llm.types import LLMConfigError

PROMPTS_DIR = Path(__file__).resolve().parent

EXTRACT_V1 = "extract_v1"
# v2 changes only rule 8: it gives claims a word budget (at most 15 words) and states the
# 120-character limit, because v1 replies broke that limit on 73% of pilot papers.
EXTRACT_V2 = "extract_v2"
# v3 changes only rule 2 of v2: quotes of at most 20 words, and over 25 is rejected, because
# 55 of 80 claims v2 lost in the pilot had verbatim quotes just over the 25-word limit.
EXTRACT_V3 = "extract_v3"
EXTRACTION_PROMPT_VERSION = EXTRACT_V3  # the version new extractions use
# Phase 6: theme labels over a cluster fact sheet (plan section 12.2).
LABEL_V1 = "label_v1"
LABEL_PROMPT_VERSION = LABEL_V1
# Phase 6: the cited overview over the overview fact sheet (plan section 12.3).
OVERVIEW_V1 = "overview_v1"
OVERVIEW_PROMPT_VERSION = OVERVIEW_V1
# Learning step A4.5 (docs/PHASE_8_LEARNING_A4_PLAN.md section 7): deep extraction over a
# paper's passages, the course planner, the lesson writer and the support checker. The
# deep extraction version is part of the deep insight cache key; the other three are part of
# the course's and each lesson's re-run key.
DEEP_EXTRACT_V1 = "deep_extract_v1"
DEEP_EXTRACT_PROMPT_VERSION = DEEP_EXTRACT_V1
PLAN_V1 = "plan_v1"
PLAN_PROMPT_VERSION = PLAN_V1
LESSON_V1 = "lesson_v1"
LESSON_PROMPT_VERSION = LESSON_V1
# February release N2: `lesson_v1` with the same rules, for the short guide's newcomer reader
# (how to teach is spelled out). Used only when `build_course` gets a guide.
GUIDE_LESSON_V1 = "guide_lesson_v1"
GUIDE_LESSON_PROMPT_VERSION = GUIDE_LESSON_V1
CHECK_V1 = "check_v1"
CHECK_PROMPT_VERSION = CHECK_V1

# Teaching method v2 (docs/TEACHING_METHOD_V2.md): plan a journey, write, review and correct a
# lesson. A correction is sent `journey_revise_v4` followed by `journey_lesson_v3`.
# The v2 texts describe the compact block of `app/learn/journey/wire.py`; v1 never got an answer.
JOURNEY_PLAN_V1 = "journey_plan_v1"
JOURNEY_LESSON_V1 = "journey_lesson_v1"
JOURNEY_REVIEW_V1 = "journey_review_v1"
JOURNEY_REVISE_V1 = "journey_revise_v1"
JOURNEY_LESSON_V2 = "journey_lesson_v2"
JOURNEY_REVISE_V2 = "journey_revise_v2"
JOURNEY_PLAN_V2 = "journey_plan_v2"  # 8 to 10 lessons, as the method says
JOURNEY_REVISE_V3 = "journey_revise_v3"  # what depends on a removed block goes too
JOURNEY_PLAN_V3 = "journey_plan_v3"  # the running example is told in words
JOURNEY_LESSON_V3 = "journey_lesson_v3"  # no sums in sentences; a source is a reference
JOURNEY_REVISE_V4 = "journey_revise_v4"  # the review only suggests; the writer judges it

# Version -> sha256 of the file's text (newlines normalised to "\n").
PINNED_DIGESTS: dict[str, str] = {
    EXTRACT_V1: "59b1c2b8abf0d27907c5d2940dad93ea2e54f0bec0daf1cc3d8f5a1397dddc40",
    EXTRACT_V2: "9b3c86186d3d4b9e1dc81cb8eeaf9088380ef22c5aeb4e72d2ca1ec6e78b206a",
    EXTRACT_V3: "2495a5e13db57539eb2abbf9aaa268339a7324b14c13add24fa76d11539b8a24",
    LABEL_V1: "655a41f625050829ac1fa96116946df72bbd775bfa260b521cd6fde7ea7470cf",
    OVERVIEW_V1: "c5235920b898a9844acd4b8a3a20996c6f768b99de836476d96c92d8a8384071",
    DEEP_EXTRACT_V1: "e54cc9c07e276a1a8f5eae67e6fe2bf26a4817922df233765b8315778b3d1020",
    PLAN_V1: "fd8e3a287028913821bc3d10b2c83d22762e010cd969416699054d94768ffedf",
    LESSON_V1: "e4f183d0c42de7f6116d5d119af504cbecf82757652acf01e26dfa7ec2428a03",
    GUIDE_LESSON_V1: "1837894b5ebd9a31d8cb63f8e0749ab3c315de0559da58210dd6b1ece340471f",
    CHECK_V1: "c1964f869b5bd477077b81ee89593eaff0f493d80a32d2d4b119d710e32eb2fa",
    JOURNEY_PLAN_V1: "ec66768ad31a8e1924f69f75123df056b39df9c7851e2c45ddc0d4a9a8959b54",
    JOURNEY_LESSON_V1: "4e134cecbc368090d686497a58662a0927e26d1a564f3d2a11f6be4099e19ebd",
    JOURNEY_REVIEW_V1: "3dff2e1468efa5336d54d43d77b1dd106f17ece21abe0739dcfd93cca530784f",
    JOURNEY_REVISE_V1: "59c013d3ebf2f517b112abf90d83bbb9d9f90f620248822723f7a21d330057db",
    JOURNEY_LESSON_V2: "ccc452ea5fd41b298acfdf82751d2c3a201adfabf5968d1a6773352ad8d3bd7f",
    JOURNEY_REVISE_V2: "fdff7821146382a342b003c064959aca0664206553729fe096282c53563f259f",
    JOURNEY_PLAN_V2: "2c4d39b79ca15a8bd63b72bb6d6e895b07b0be64c4567e6a7f6334aa83bc0d0c",
    JOURNEY_REVISE_V3: "d0a9dfb3bb61a594bd53a1789e1642a09cd2e07e610358e542061196df7cb3cf",
    JOURNEY_PLAN_V3: "4c9b6b6d9c36ab29df8f288a383a25acd5a71f92f7df9be1677f7891ca657a44",
    JOURNEY_LESSON_V3: "0e87924d4ac794f699f63e25a2e6cfad0ea8bc2428ceb1d38e648be907defcf9",
    JOURNEY_REVISE_V4: "e076ba553df840bca261bb31be83caab4a0533c86d70fda7e63aff99ff8e09d2",
}


class PromptError(LLMConfigError):
    """A prompt version is unknown, missing, or its text does not match its pin."""


@dataclass(frozen=True)
class Prompt:
    version: str
    text: str
    sha256: str


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_prompt(version: str, *, directory: Path = PROMPTS_DIR) -> Prompt:
    """The prompt for `version`, verified against its pinned digest."""
    if version not in PINNED_DIGESTS:
        raise PromptError(f"unknown prompt version {version!r}")
    path = directory / f"{version}.txt"
    try:
        # Text mode turns any "\r\n" into "\n", so a Windows checkout hashes the same.
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise PromptError(f"cannot read prompt {path}: {exc}") from exc
    actual = digest(text)
    if actual != PINNED_DIGESTS[version]:
        raise PromptError(
            f"prompt {version} changed (sha256 {actual}); prompts are immutable once "
            "versioned, so add a new version instead of editing this one"
        )
    return Prompt(version, text, actual)


@lru_cache
def extraction_prompt() -> Prompt:
    """The current extraction prompt, loaded and verified once per process."""
    return load_prompt(EXTRACTION_PROMPT_VERSION)


@lru_cache
def label_prompt() -> Prompt:
    """The current theme-label prompt, loaded and verified once per process."""
    return load_prompt(LABEL_PROMPT_VERSION)


@lru_cache
def overview_prompt() -> Prompt:
    """The current overview prompt, loaded and verified once per process."""
    return load_prompt(OVERVIEW_PROMPT_VERSION)


@lru_cache
def deep_extract_prompt() -> Prompt:
    """The current deep extraction prompt, loaded and verified once per process."""
    return load_prompt(DEEP_EXTRACT_PROMPT_VERSION)


@lru_cache
def plan_prompt() -> Prompt:
    """The current course planner prompt, loaded and verified once per process."""
    return load_prompt(PLAN_PROMPT_VERSION)


@lru_cache
def guide_lesson_prompt() -> Prompt:
    """The short guide's lesson writer prompt, loaded and verified once per process."""
    return load_prompt(GUIDE_LESSON_PROMPT_VERSION)


@lru_cache
def lesson_prompt() -> Prompt:
    """The current lesson writer prompt, loaded and verified once per process."""
    return load_prompt(LESSON_PROMPT_VERSION)


@lru_cache
def check_prompt() -> Prompt:
    """The current support checker prompt, loaded and verified once per process."""
    return load_prompt(CHECK_PROMPT_VERSION)
