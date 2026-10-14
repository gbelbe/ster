"""Ask the chosen agent for one SPARQL query, and get it back: no page, no conversation, no streaming.

The same recipes and the same choice (``choice.py``) as the page, run once and waited for. The agent is given the
ontology's vocabulary in the prompt and, through the recipe, ster's MCP tools to look further. It is told to answer
with a query and not to run it: the caller shows the query for the user to review.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import choice, rules, runner
from .launcher import RECIPES

DEFAULT_TIMEOUT = 180.0
_LIST_CAP = (
    60  # entries kept of each long list in the vocabulary: enough to orient, small enough to read
)
_VOCAB_CAP = 8000  # characters of vocabulary put in the prompt
_ERROR_CAP = 400

SYSTEM_PROMPT = """\
You turn a question about an ontology into one SPARQL query. The prompt lists the ontology's real prefixes,
predicates and types; use only those. If a term is not in the list, look it up with the ster tools
(search_entities, get_entity) before using it. Never invent a URI or a predicate.
Answer with the SPARQL query only, in one ```sparql fenced block, with the PREFIX lines it needs. Do not run it,
do not explain it. Select the IRI of every entity you return as a column of its own, before its label."""

_FENCE = re.compile(r"```[ \t]*(?:sparql)?[ \t]*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_STARTS_LIKE_QUERY = re.compile(
    r"\s*(?:PREFIX|BASE|SELECT|ASK|CONSTRUCT|DESCRIBE)\b", re.IGNORECASE
)


@dataclass(frozen=True)
class Endpoint:
    """Where ster's MCP server is and the token it wants: how the agent reaches the ontology."""

    url: str
    token: str


@dataclass(frozen=True)
class Request:
    """One question and everything the agent is given with it."""

    question: str
    vocabulary: Mapping[str, Any]
    ster: Endpoint  # for the agent to look further than the vocabulary
    project: Path  # where the agent runs, and where a project's own agent choice lives
    recipes_dir: Path = RECIPES
    model: str | None = None
    timeout: float = DEFAULT_TIMEOUT


@dataclass(frozen=True)
class Generated:
    """The outcome: a query, or why there is none. *agent* names who answered, when one did."""

    sparql: str | None = None
    error: str | None = None
    agent: str | None = None


def extract_sparql(answer: str) -> str | None:
    """The query in an agent's answer: its fenced block, else the whole answer when it reads as a query."""
    if m := _FENCE.search(answer):
        return m.group(1).strip() or None
    text = answer.strip()
    return text if _STARTS_LIKE_QUERY.match(text) else None


def _capped(value: Any) -> Any:
    """*value* with every long list cut to ``_LIST_CAP`` entries, so the prompt stays readable."""
    if isinstance(value, list):
        return [_capped(v) for v in value[:_LIST_CAP]]
    if isinstance(value, dict):
        return {k: _capped(v) for k, v in value.items()}
    return value


def build_prompt(question: str, vocabulary: Mapping[str, Any]) -> str:
    vocab = json.dumps(_capped(dict(vocabulary)), ensure_ascii=False, separators=(",", ":"))
    return f"Ontology vocabulary:\n{vocab[:_VOCAB_CAP]}\n\nQuestion: {question}\n"


def _events(agent: runner.Agent, stdout: str) -> list[dict]:
    """The neutral events in what an events-protocol agent printed (its rules applied, if it has any)."""
    translator = rules.Rules(agent.stream) if agent.stream else None
    found: list[dict] = []
    for line in stdout.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict):
            found.extend(translator.apply(ev) if translator else [ev])
    return found


def _last_step_text(events: list[dict]) -> str:
    """What the final step wrote: the answer of an agent that streams steps but never says it is done."""
    steps = [e["step"] for e in events if e.get("e") == "text_delta"]
    last = steps[-1] if steps else None
    return "".join(
        e.get("text", "") for e in events if e.get("e") == "text_delta" and e["step"] == last
    )


def _answer_of(agent: runner.Agent, stdout: str) -> tuple[str, str | None]:
    """``(answer text, error)`` from an agent's output, in whichever form its recipe prints it."""
    if agent.output == "text" and not agent.translate and not agent.stream:
        return runner.AnsiStripper().feed(stdout), None
    events = _events(agent, stdout)
    done = next((e for e in reversed(events) if e.get("e") == "done"), None)
    if done and done.get("status") == "error":
        return "", str(done.get("error") or done.get("answer") or "the agent reported an error")
    if done and done.get("answer"):
        return str(done["answer"]), None
    return _last_step_text(events), None


def _start(
    agent: runner.Agent, inv: runner.Invocation, cwd: Path, timeout: float
) -> tuple[str, str | None]:
    """Run the agent (and its translator, if any) to the end. ``(stdout, error)``."""
    env = {**os.environ, **agent.environment(inv)}
    stdin = inv.prompt if agent.stdin == "prompt" else None
    try:
        first = subprocess.run(  # noqa: S603 — the argv is the user's own recipe
            agent.argv(inv),
            input=stdin,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            env=env,
            stdin=None if stdin is not None else subprocess.DEVNULL,
        )
        out = first
        if agent.translate:
            out = subprocess.run(  # noqa: S603
                agent.translate,
                input=first.stdout,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=cwd,
            )
    except subprocess.TimeoutExpired:
        return "", f"{agent.label} did not answer within {timeout:g} s."
    except OSError as exc:
        return "", f"{agent.label} could not be started: {exc}"
    if first.returncode != 0 and not first.stdout.strip():
        return "", (
            first.stderr.strip()[-_ERROR_CAP:] or f"{agent.label} exited with {first.returncode}."
        )
    return out.stdout, None


def run_agent(agent: runner.Agent, request: Request) -> Generated:
    """Ask *agent* once; the query it answers with, or the reason there is none."""
    if agent.kind == "model":
        return Generated(
            error="Query generation does not support model servers yet; pick an agent.",
            agent=agent.label,
        )
    inv = runner.Invocation(
        prompt=build_prompt(request.question, request.vocabulary),
        system_prompt=SYSTEM_PROMPT,
        session=None,
        model=request.model,
        ster_url=request.ster.url,
        ster_token=request.ster.token,
        recipes_dir=request.recipes_dir,
    )
    stdout, error = _start(agent, inv, request.project, request.timeout)
    if error is None:
        answer, error = _answer_of(agent, stdout)
    if error:
        return Generated(error=error, agent=agent.label)
    sparql = extract_sparql(answer)
    if sparql is None:
        return Generated(error=f"{agent.label} returned no SPARQL query.", agent=agent.label)
    return Generated(sparql=sparql, agent=agent.label)


def generate(request: Request, env: Mapping[str, str] | None = None) -> Generated:
    """Pick the agent the way the page does (project choice, global choice, environment) and ask it once."""
    env = dict(os.environ if env is None else env)
    recipes = runner.load_recipes(request.recipes_dir)
    custom = runner.from_env(env)
    wanted = choice.resolve(
        request.project / ".ster" / "agent-app" / "agent.json", env.get("ASK_RECIPE")
    )
    agent = runner.select(recipes, custom, wanted)
    if agent is None:
        return Generated(error=runner.why_none(recipes, custom, wanted)["text"])
    return run_agent(agent, request)
