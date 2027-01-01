"""menu-taste taskset and env: pick the dish that was removed from a caterer's menu.

Evals read a frozen question set (``questions_path``); without one, the taskset builds
questions from the bundled synthetic sample, for smoke tests only.
"""

from __future__ import annotations

import os

from pydantic import model_validator

import verifiers.v1 as vf

from .cloze import LETTERS, SYSTEM_PROMPT, cloze_questions
from .questions import load_question_set, record, to_row
from .schema import load_menus, sample_corpus_path
from .scoring import extract_letter

PACKAGE_PREFIX = "package:"


class MenuTasteData(vf.TaskData):
    answer: str
    """The right letter, after ``rotation``."""
    num_options: int
    menu_id: str
    course: str
    rotation: int = 0
    target: str
    """The hidden dish."""
    options: list[str]
    """Option dish names in the order shown."""


class MenuTasteTask(vf.Task[MenuTasteData]):
    @property
    def key(self) -> str:
        """The durable question id; ``Task``'s default hashes the data, which carries
        the run-local ``idx``."""
        return self.data.id or self.hash

    def letter(self, trace: vf.Trace) -> str | None:
        return extract_letter(trace.last_reply, self.data.num_options)

    async def finalize(self, trace: vf.Trace, runtime: vf.Runtime) -> None:
        """Record the rollout as a match between the model and the question, which
        wins when the answer is wrong or missing, so `lab-ratings` gives each question
        a difficulty on the models' scale. Questions cut from one menu share a
        `cluster`, so rating intervals resample menus. Verifiers skips this hook for
        a rollout that failed, such as on a provider error, so that rollout records
        no match."""
        correct = self.letter(trace) == self.data.answer
        trace.info["seat"] = "model"
        trace.info["match"] = {
            "eval": "menu-taste",
            "id": trace.id,
            "bots": {"question": self.data.id},
            "finished": True,
            "winner": "model" if correct else "question",
            "cluster": self.data.menu_id,
        }

    @vf.reward(weight=1.0)
    async def correct_choice(self, trace: vf.Trace) -> float:
        """1.0 if the letter in the last <answer> tag is the hidden dish."""
        return float(self.letter(trace) == self.data.answer)

    @vf.metric
    async def answered(self, trace: vf.Trace) -> float:
        """1.0 if the reply held any valid letter in <answer> tags."""
        return float(self.letter(trace) is not None)

    async def validate(self, runtime: vf.Runtime) -> bool:
        """The key is a valid letter and points at the hidden dish."""
        data = self.data
        return (
            data.answer in LETTERS[: data.num_options]
            and len(data.options) == data.num_options
            and data.options[LETTERS.index(data.answer)] == data.target
        )


class MenuTasteConfig(vf.TasksetConfig):
    questions_path: str | None = None
    """Frozen question set (``menu-taste-questions build``); falls back to
    ``$MENU_TASTE_QUESTIONS``, then to questions built from the bundled synthetic
    sample for smoke tests. ``package:<path>`` reads ``<path>`` from the package's
    ``data/`` directory, where a hosted run's question files are bundled."""
    rotation: int = 0
    """Shift every question's options by this many places, to check position bias."""


class MenuTasteTaskset(vf.Taskset[MenuTasteTask, MenuTasteConfig]):
    def load(self) -> list[MenuTasteTask]:
        config = self.config
        path = config.questions_path or os.environ.get("MENU_TASTE_QUESTIONS")
        if path:
            if path.startswith(PACKAGE_PREFIX):
                # A set bundled into the package (hosted training) has no known path.
                path = str(
                    sample_corpus_path().parent / path.removeprefix(PACKAGE_PREFIX)
                )
            records = load_question_set(path)
        else:
            sample = load_menus(sample_corpus_path())
            records = [record(q) for q in cloze_questions(sample)]
            path = "the bundled sample"
        if not records:
            raise ValueError(f"No questions in {path}.")
        tasks = []
        for rec in records:
            n_options = len(rec.get("options") or [])
            if not 2 <= n_options <= len(LETTERS):
                raise ValueError(
                    f"{rec.get('id')}: {n_options} options is outside the 2.."
                    f"{len(LETTERS)} the prompt can show"
                )
            row = to_row(rec, config.rotation)
            info = row["info"]
            r = config.rotation % len(info["options"])
            data = MenuTasteData(
                id=rec["id"],
                prompt=row["question"],
                system_prompt=SYSTEM_PROMPT,
                answer=row["answer"],
                num_options=len(rec["options"]),
                menu_id=info["menu_id"],
                course=info["course"],
                rotation=config.rotation,
                target=info["target"],
                options=info["options"][r:] + info["options"][:r],
            )
            tasks.append(MenuTasteTask(data, config.task))
        return tasks


class MenuTasteEnvConfig(vf.SingleAgentEnvConfig):
    agent: vf.AgentConfig = vf.AgentConfig(
        harness={"id": "null"}, runtime=vf.SubprocessConfig(), max_turns=1
    )
    """A plain chat (the tools-only ``null`` harness with no tools) on the local
    subprocess runtime, one reply per question."""

    @model_validator(mode="after")
    def _refuse_code_harnesses(self) -> "MenuTasteEnvConfig":
        for role, harness_config in self.agent_harnesses().items():
            if vf.load_harness(harness_config).EXECUTES_CODE:
                raise ValueError(
                    f"menu-taste needs a harness that can't run code; {role!r} uses "
                    f"{harness_config.id!r}, which could read the answer key. Use "
                    "--env.agent.harness.id null."
                )
        return self


class MenuTasteEnv(vf.SingleAgentEnv, vf.Env[MenuTasteEnvConfig]):
    """The single-agent env with menu-taste's defaults pinned.

    Harnesses that execute code are refused: a shell on the evaluator host could read
    the question set's answer key or the private corpus instead of judging the menu.
    """
