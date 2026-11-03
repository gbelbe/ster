"""BDD step definitions for the New-TUI ontology browser (ster.tui)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from unittest.mock import patch

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import store
from ster.model import Concept, ConceptScheme, Definition, Label, LabelType, Taxonomy
from ster.tui.app import OntologyApp

pytestmark = pytest.mark.tui  # noqa: V107  # pytest reads it

scenarios("../../features/tui/new_tui.feature")

DEMO = Path(__file__).resolve().parents[2].parent / "ster" / "tui" / "demo.ttl"
ZOO = "https://example.org/zoo/"
SKOS_NS = "https://example.org/skos/"

PLACEHOLDER = "Select a class"


@pytest.fixture
def ctx():
    return {}


# ── session helper: open the app, run an action, capture end-state ──────────────


def _session(ctx, action: Callable[..., Awaitable[None]] | None = None) -> None:
    async def scenario() -> None:
        app = OntologyApp(ctx["taxonomy"], source="demo")
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            if action is not None:
                await action(app, pilot)
                for _ in range(3):
                    await pilot.pause()
            ctx["nodes"] = set(app._uri_nodes)
            ctx["parent_data"] = {
                u: (n.parent.data if n.parent else None) for u, n in app._uri_nodes.items()
            }
            ctx["visible"] = {u: (n.line >= 0) for u, n in app._uri_nodes.items()}
            ctx["detail"] = app._detail_text

    asyncio.run(scenario())


# ── Given ───────────────────────────────────────────────────────────────────--


@given("the zoo ontology is open in the New-TUI")  # noqa: V103  # pytest-bdd reads it
def given_zoo_open(ctx):
    ctx["taxonomy"] = store.load(DEMO)
    _session(ctx)  # capture the initial tree


@given(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('a SKOS scheme "{scheme}" with concepts "{a}" and "{b}" is open in the New-TUI')
)
def given_skos_open(ctx, scheme, a, b):
    t = Taxonomy()
    s = ConceptScheme(uri=SKOS_NS + scheme, labels=[Label(lang="en", value=scheme)])
    t.schemes[s.uri] = s
    for name, defn in ((a, "A small feline."), (b, "A loyal dog.")):
        c = Concept(
            uri=SKOS_NS + name,
            top_concept_of=s.uri,
            labels=[Label(lang="en", value=name, type=LabelType.PREF)],
            definitions=[Definition(lang="en", value=defn)],
        )
        t.concepts[c.uri] = c
        s.top_concepts.append(c.uri)
    ctx["taxonomy"] = t
    _session(ctx)


# ── When ──────────────────────────────────────────────────────────────────────


@when(parsers.parse('I move the cursor down to the class "{name}"'))  # noqa: V103  # pytest-bdd reads it
def when_cursor_down_to(ctx, name):
    target = ZOO + name

    async def act(app, pilot):
        tree = app.query_one("#ont-tree")  # classes live in the ontology pane
        app._select_panel("ont-tree")
        await pilot.press("enter")  # open the pane → item layer, then walk the items
        await pilot.pause()
        for _ in range(20):
            node = tree.cursor_node
            if node is not None and node.data == target:
                break
            await pilot.press("down")
            await pilot.pause()

    _session(ctx, act)


@when(parsers.parse('I search for "{query}"'))  # noqa: V103  # pytest-bdd reads it
def when_search(ctx, query):
    async def act(app, pilot):
        if query.startswith("http"):  # a URI → exercise jump_to directly (incl. not-found)
            app.jump_to(query)
        else:  # a term → drive the fuzzy command palette end-to-end
            await pilot.press("slash")
            await pilot.pause()
            await pilot.press(*query)
            for _ in range(3):
                await pilot.pause()
            await pilot.press("enter")

    _session(ctx, act)


@when(parsers.parse('I select the class "{name}"'))  # noqa: V103  # pytest-bdd reads it
def when_select_class(ctx, name):
    async def act(app, pilot):
        app.jump_to(ZOO + name)

    _session(ctx, act)


@when("I expand the whole tree")  # noqa: V103  # pytest-bdd reads it
def when_expand_all(ctx):
    from textual.widgets import Tree

    async def act(app, pilot):
        # Expand every pane (the class hierarchy now lives in its own #ont-tree pane).
        for tid in ("#tree", "#ont-tree", "#prop-tree"):
            app.query_one(tid, Tree).root.expand_all()
        await pilot.pause()

    _session(ctx, act)


@when("I step right into the detail panel, down a row, then Escape back to the tree")  # noqa: V103  # pytest-bdd reads it
def when_arrow_navigate(ctx):
    from textual.widgets import Tree

    from ster.tui.detail_view import DetailRow

    async def act(app, pilot):
        app.jump_to(ZOO + "Person")  # populate the detail pane (a class → ontology pane)
        await pilot.pause()
        app.query_one("#ont-tree", Tree).focus()  # Person lives in the ontology pane
        await pilot.pause()
        await pilot.press("right")  # tree → detail
        await pilot.pause()
        await pilot.press("down")  # next row
        await pilot.pause()
        ctx["row_focused"] = isinstance(app.focused, DetailRow)
        await pilot.press("escape")  # detail → back to selecting the panel (its header)
        await pilot.pause()
        ctx["tree_focused"] = app.focused is app.query_one("#ont-tree", Tree)

    _session(ctx, act)


@when(parsers.parse('I run "ster show" on the zoo ontology'))  # noqa: V103  # pytest-bdd reads it
def when_run_cli(ctx):
    from typer.testing import CliRunner

    from ster.cli import app as cli_app

    with (
        patch("ster.tui._launch.launch_file", return_value=store.load(DEMO)) as launch,
        patch("ster.git.manager.GitManager") as gm,
        # _open_viewer refuses to start the Textual app without a tty (it spins the
        # event loop forever there). CliRunner gives us neither stream as a
        # terminal, so stand in for the one the real user has.
        patch("ster.cli._viewer._is_interactive_terminal", return_value=True),
    ):
        gm.return_value.is_enabled.return_value = False  # skip the git commit/push flow
        result = CliRunner().invoke(cli_app, ["show", str(DEMO)])
    ctx["cli_result"] = result
    ctx["launch"] = launch


@when("I click the URL in an individual's comment")  # noqa: V103  # pytest-bdd reads it
def when_click_url_in_comment(ctx):
    url = "https://example.org/zoo/handbook"

    async def act(app, pilot):
        import types

        from rich.console import Console
        from rich.style import Style

        from ster.tui.detail_view import DetailRow, _markdown_row_content, _renders_markdown

        # give an individual a comment with a bare URL, then render its detail pane
        app.tax.owl_individuals[ZOO + "Rex"].comments.append(
            Definition(lang="en", value=f"See {url} for details")
        )
        app._show(ZOO + "Rex")
        await pilot.pause()

        # the comment row renders as Markdown carrying the URL as a Rich hyperlink
        row = next(
            r
            for r in app.query(DetailRow)
            if isinstance(r.field.value, str)
            and url in r.field.value
            and _renders_markdown(r.field)
        )
        con = Console(force_terminal=True)
        links = {
            seg.style.link
            for seg in con.render(_markdown_row_content(row.field, actionable=True))
            if seg.style and seg.style.link
        }
        assert url in links  # the row genuinely contains a clickable link

        import webbrowser

        opened: list[str] = []
        # a click landing on the link carries its URL in event.style.link
        with patch.object(webbrowser, "open", lambda u, *a, **k: opened.append(u) or True):
            row.on_click(types.SimpleNamespace(style=Style(link=url)))
        ctx["opened"] = opened

    _session(ctx, act)


# ── Then ──────────────────────────────────────────────────────────────────────


@when("I inspect the navigation panes")  # noqa: V103  # pytest-bdd reads it
def when_inspect_panes(ctx):
    from textual.widgets import Tree

    def uris(tree):
        out = set()

        def walk(node):
            if node.data:
                out.add(node.data)
            for child in node.children:
                walk(child)

        walk(tree.root)
        return out

    async def act(app, pilot):
        # The class hierarchy now spans the unified (#tree) and ontology (#ont-tree) panes.
        ctx["main_uris"] = uris(app.query_one("#tree", Tree)) | uris(
            app.query_one("#ont-tree", Tree)
        )
        ctx["prop_uris"] = uris(app.query_one("#prop-tree", Tree))

    _session(ctx, act)


@then(parsers.parse('the property "{label}" is in the properties pane'))  # noqa: V103  # pytest-bdd reads it
def then_property_in_pane(ctx, label):  # noqa: ARG001
    assert ZOO + "hasOwner" in ctx["prop_uris"]
    assert ZOO + "hasOwner" not in ctx["main_uris"]


@then(parsers.parse('the class "{name}" stays in the main tree, not the properties pane'))  # noqa: V103  # pytest-bdd reads it
def then_class_in_main_only(ctx, name):
    assert ZOO + name in ctx["main_uris"]
    assert ZOO + name not in ctx["prop_uris"]


@then("a detail row was focused along the way")  # noqa: V103  # pytest-bdd reads it
def then_row_focused(ctx):
    assert ctx["row_focused"]


@then("the tree is focused at the end")  # noqa: V103  # pytest-bdd reads it
def then_tree_focused(ctx):
    assert ctx["tree_focused"]


@then(parsers.parse('the tree contains the class "{name}"'))  # noqa: V103  # pytest-bdd reads it
def then_tree_has_class(ctx, name):
    assert ZOO + name in ctx["nodes"]


@then(parsers.parse('the tree contains the property "{label}"'))  # noqa: V103  # pytest-bdd reads it
def then_tree_has_property(ctx, label):  # noqa: ARG001
    assert ZOO + "hasOwner" in ctx["nodes"]


@then(parsers.parse('the individual "{ind}" is nested under the class "{cls}"'))  # noqa: V103  # pytest-bdd reads it
def then_individual_nested(ctx, ind, cls):
    assert ctx["parent_data"][ZOO + ind] == ZOO + cls


@then(parsers.parse('the detail panel shows "{text}"'))  # noqa: V103  # pytest-bdd reads it
def then_detail_shows(ctx, text):
    assert text in ctx["detail"]


@then(parsers.parse('the detail panel shows its owner "{owner}"'))  # noqa: V103  # pytest-bdd reads it
def then_detail_owner(ctx, owner):
    assert owner in ctx["detail"]


@then(parsers.parse('the detail panel shows the comment "{comment}"'))  # noqa: V103  # pytest-bdd reads it
def then_detail_comment(ctx, comment):
    assert comment in ctx["detail"]


@then(parsers.parse('the class "{name}" is visible in the tree'))  # noqa: V103  # pytest-bdd reads it
def then_class_visible(ctx, name):
    assert ctx["visible"][ZOO + name]


@then("the detail panel still shows the overview")  # noqa: V103  # pytest-bdd reads it
def then_detail_overview(ctx):
    # An unknown jump leaves the detail unchanged — and the view now opens on the
    # ontology overview (no Overview leaf), whose Identity row carries the base URI.
    assert "https://example.org/zoo/" in ctx["detail"]
    assert PLACEHOLDER not in ctx["detail"]


@then(parsers.parse('the tree contains the scheme "{scheme}"'))  # noqa: V103  # pytest-bdd reads it
def then_tree_has_scheme(ctx, scheme):
    assert SKOS_NS + scheme in ctx["nodes"]


@then(parsers.parse('selecting the concept "{name}" shows its definition "{defn}"'))  # noqa: V103  # pytest-bdd reads it
def then_concept_definition(ctx, name, defn):
    async def act(app, pilot):
        app.jump_to(SKOS_NS + name)

    _session(ctx, act)
    assert defn in ctx["detail"]


@then("that URL is opened in the system browser")  # noqa: V103  # pytest-bdd reads it
def then_url_opened(ctx):
    assert ctx["opened"] == ["https://example.org/zoo/handbook"]


@then("the browser is launched with that ontology")  # noqa: V103  # pytest-bdd reads it
def then_cli_launched(ctx):
    assert ctx["cli_result"].exit_code == 0, ctx["cli_result"].output
    ctx["launch"].assert_called_once()
    (path,), kwargs = ctx["launch"].call_args
    assert kwargs.get("source") == "demo.ttl"
    assert path == DEMO
