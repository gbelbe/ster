"""The notice a web page shows when ster reloaded the ontology: the script every page carries."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from ster import reload_notice
from ster.reload_notice import script_tag, with_notice

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

ASSET = Path(reload_notice.__file__).parent / "assets" / "reload_notice.js"


def _config(tag: str) -> dict:
    """The settings object the tag hands to the script."""
    found = re.search(r"globalThis\.__STER_RELOAD__=(\{.*?\});</script>", tag)
    assert found, tag
    return json.loads(found.group(1).replace("\\u003c", "<"))


@pytest.mark.parametrize("live", [True, False])
def test_the_tag_hands_the_script_its_token_and_whether_the_page_redraws_itself(live) -> None:
    assert _config(script_tag("tok-1", live=live)) == {"token": "tok-1", "live": live}


def test_the_tag_carries_the_script_itself() -> None:
    tag = script_tag("tok", live=True)

    assert tag.endswith(f"<script>{ASSET.read_text(encoding='utf-8')}</script>")


def test_a_token_cannot_close_the_script_early() -> None:
    tag = script_tag("a</script><b>", live=False)

    assert "a</script>" not in tag
    assert _config(tag)["token"] == "a</script><b>"


def test_a_page_without_a_token_is_left_as_it_is() -> None:
    page = "<html><body>x</body></html>"

    assert with_notice(page, "", live=True) == page


@pytest.mark.parametrize(
    ("page", "before"),
    [
        ("<html><body><p>x</p></body></html>", "</body></html>"),
        ("<HTML><BODY><p>x</p></BODY></HTML>", "</BODY></HTML>"),
        ("<body>var s='</body>';</body>", "</body>"),  # the last one closes the page
    ],
)
def test_the_notice_goes_before_the_end_of_the_body(page: str, before: str) -> None:
    tag = script_tag("tok", live=False)

    assert with_notice(page, "tok", live=False) == page[: -len(before)] + tag + before


def test_a_page_with_no_body_gets_the_notice_at_its_end() -> None:
    assert with_notice("<p>x</p>", "tok", live=True) == "<p>x</p>" + script_tag("tok", live=True)


def test_the_script_names_the_files_and_stays_quiet_for_ster_s_own_edits() -> None:
    source = ASSET.read_text(encoding="utf-8")

    assert "/api/events?token=" in source
    assert "data.changed?.length" in source  # an event with no file names shows nothing
    assert (
        "globalThis.self !== globalThis.top" in source
    )  # a page inside another leaves the notice to the outer page


def test_the_notice_behaves_in_a_page() -> None:
    """Shows only for an event that names files, offers a reload only on a page that keeps its drawing, and is silent
    inside another page or without a token (checked by node against a stub page)."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    script = Path(__file__).parent / "js" / "reload_notice_toast.cjs"

    done = subprocess.run(
        [node, str(script), str(ASSET)], capture_output=True, text=True, timeout=60, check=False
    )

    assert (done.returncode, done.stdout.strip()) == (0, "toast behaviour ok"), done.stderr
