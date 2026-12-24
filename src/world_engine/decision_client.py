"""One closed choice asked to a model, its answer validated by code (TICKET-0133, the desk's decisions).

`decide` asks one `Question` -- 2 to 26 options -- about a `state`, and
returns a `Decision` whose `choice` is always one of the options. Two
engines, picked from the model's name: a decision model (`nimble`, `tev1`,
`clef-flash`, `clef`) through `ollama_client.system_one`, which gives a
confidence; any other model through `ollama_client.chat` and a JSON schema,
where « sur » stands for 1.0 and « hésite » for 0.0. Reads no database and
writes nothing; stdlib plus the two sibling modules, so the bench runs it alone.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable

from . import llm_parse, ollama_client

MIN_OPTIONS = 2
MAX_OPTIONS = 26
QUESTION_NAME = "decision"
DECISION_MODELS: tuple[str, ...] = ("nimble", "tev1", "clef-flash", "clef")


class DecisionError(RuntimeError):
    """The model's answer is not one of the options."""


@dataclass(frozen=True)
class Option:
    key: str          # ASCII, what the model answers
    description: str  # French, what the model reads


@dataclass(frozen=True)
class Question:
    instructions: str
    options: tuple[Option, ...]

    def __post_init__(self) -> None:
        keys = [o.key for o in self.options]
        if not MIN_OPTIONS <= len(keys) <= MAX_OPTIONS:
            raise ValueError(f"a decision takes {MIN_OPTIONS} to {MAX_OPTIONS} options, got {len(keys)}")
        if len(set(keys)) != len(keys):
            raise ValueError("a decision's option keys must be unique")


@dataclass(frozen=True)
class Decision:
    choice: str
    confidence: float          # 0..1
    ranked: tuple[str, ...]    # every option key, the likeliest first
    engine: str                # "systemone" | "chat"


def engine_for(model: str) -> str:
    """`systemone` for a decision model's name, else `chat`; the registry
    path and the tag are ignored (`library/nimble:9b` -> `nimble`)."""
    name = model.rsplit("/", 1)[-1].split(":", 1)[0].lower()
    return "systemone" if name in DECISION_MODELS else "chat"


def _rank(question: Question, first: list[str]) -> tuple[str, ...]:
    keys = [o.key for o in question.options]
    head = [k for k in dict.fromkeys(first) if k in keys]
    return tuple(head + [k for k in keys if k not in head])


def _system_one(question: Question, state: dict, model: str, post: Callable[..., dict]) -> Decision:
    answers = post(model=model, state=state, questions={QUESTION_NAME: {
        "type": "choice", "instructions": question.instructions,
        "criteria": {o.key: o.description for o in question.options},
    }})
    answer = answers.get(QUESTION_NAME)
    answer = answer if isinstance(answer, dict) else {}
    choice = answer.get("choice")
    if choice not in {o.key for o in question.options}:
        raise DecisionError(f"réponse hors liste : {choice!r}")
    probabilities = answer.get("probabilities")
    probabilities = probabilities if isinstance(probabilities, dict) else {}
    confidence = answer.get("confidence")
    confidence = float(confidence) if isinstance(confidence, (int, float)) and not isinstance(confidence, bool) else 0.0
    by_chance = sorted((k for k, p in probabilities.items() if isinstance(p, (int, float))),
                       key=lambda k: -probabilities[k])
    return Decision(choice, max(0.0, min(1.0, confidence)), _rank(question, [choice, *by_chance]), "systemone")


def options_text(question: Question) -> str:
    return "\n".join(f"- {o.key} : {o.description}" for o in question.options)


def _chat(question: Question, state: dict, model: str, system_prompt: str, user_template: str,
          chat: Callable[..., str]) -> Decision:
    keys = [o.key for o in question.options]
    schema = {
        "type": "object", "required": ["choix", "second", "certitude"],
        "properties": {
            "choix": {"type": "string", "enum": keys}, "second": {"type": "string", "enum": keys},
            "certitude": {"type": "string", "enum": ["sur", "hesite"]},
        },
    }
    user = (user_template.replace("{state}", json.dumps(state, ensure_ascii=False, indent=1))
            .replace("{question}", question.instructions).replace("{options}", options_text(question)))
    raw = chat([{"role": "system", "content": system_prompt}, {"role": "user", "content": user + "\n/no_think"}],
               model=model, format=schema, options={"temperature": 0})
    parsed = llm_parse.extract_object(raw)
    choice = parsed.get("choix")
    if choice not in keys:
        raise DecisionError(f"réponse hors liste : {choice!r}")
    confidence = 1.0 if parsed.get("certitude") == "sur" else 0.0
    return Decision(choice, confidence, _rank(question, [choice, str(parsed.get("second"))]), "chat")


def decide(question: Question, state: dict, *, model: str, system_prompt: str, user_template: str,
           chat: Callable[..., str] | None = None, post: Callable[..., dict] | None = None) -> Decision:
    """One decision. `OllamaError`, `LlmParseError` and `DecisionError`
    propagate. The two prompt texts serve the `chat` engine only."""
    if engine_for(model) == "systemone":
        return _system_one(question, state, model, post or ollama_client.system_one)
    return _chat(question, state, model, system_prompt, user_template, chat or ollama_client.chat)
