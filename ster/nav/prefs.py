"""Language and general preference persistence for the TUI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

from ster import paths
from ster.metadata_coverage import MetaProp

_STER_CONFIG_DIR: Final = paths.config_dir()

# ── lang persistence ──────────────────────────────────────────────────────────


def _lang_prefs_path() -> Path:
    return _STER_CONFIG_DIR / "lang_prefs.json"


def _load_lang_pref(file_path: Path) -> str | None:
    p = _lang_prefs_path()
    if p.exists():
        try:
            data = json.loads(p.read_text())
            return data.get(str(file_path.resolve()))
        except Exception:
            pass
    return None


def _save_lang_pref(file_path: Path, lang: str) -> None:
    p = _lang_prefs_path()
    try:
        data: dict = {}
        if p.exists():
            data = json.loads(p.read_text())
        data[str(file_path.resolve())] = lang
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2))
    except Exception:
        pass


# ── configured languages (per file) ──────────────────────────────────────────
# The set of language codes the user authors in — drives how many label / prefLabel
# / comment fields language-dependent create flows offer. Stored per taxonomy file,
# like the display-language preference.


def _configured_langs_path() -> Path:
    return _STER_CONFIG_DIR / "configured_langs.json"


def load_configured_langs(file_path: Path) -> list[str]:
    """Return the configured language codes for *file_path* (empty if unset)."""
    p = _configured_langs_path()
    if p.exists():
        try:
            data = json.loads(p.read_text())
            value = data.get(str(file_path.resolve()))
            if isinstance(value, list):
                return [str(code) for code in value]
        except Exception:
            pass
    return []


def save_configured_langs(file_path: Path, langs: list[str]) -> None:
    """Persist the configured language codes for *file_path*."""
    p = _configured_langs_path()
    try:
        data: dict = {}
        if p.exists():
            data = json.loads(p.read_text())
        data[str(file_path.resolve())] = langs
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2))
    except Exception:
        pass


# ── metadata predicate catalogs (global) ──────────────────────────────────────
# Two parallel catalogs of ``(predicate, label)`` pairs: one for the ontology
# overview's "Add metadata", one offered on individual entities. Same on-disk
# shape, so a single load/save helper backs both.


def _load_props_catalog(path: Path) -> list[MetaProp] | None:
    """Read a ``(predicate, label)`` catalog of :class:`MetaProp` from *path*, or
    ``None`` if unset. A stray ``criticity`` field on a legacy entry is ignored."""
    if path.exists():
        try:
            data = json.loads(path.read_text())
            if isinstance(data, list):
                return [
                    MetaProp(
                        str(e["predicate"]),
                        str(e.get("label", "")),
                        enforce=bool(e.get("enforce", False)),
                    )
                    for e in data
                    if isinstance(e, dict) and e.get("predicate")
                ]
        except Exception:
            pass
    return None


def _save_props_catalog(path: Path, props: list[MetaProp]) -> None:
    """Persist a ``(predicate, label)`` :class:`MetaProp` catalog to *path* (best-effort)."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        entries = [
            {"predicate": mp.predicate, "label": mp.label, "enforce": mp.enforce} for mp in props
        ]
        path.write_text(json.dumps(entries, indent=2))
    except Exception:
        pass


def _metadata_props_path() -> Path:
    return _STER_CONFIG_DIR / "metadata_props.json"


def load_metadata_props() -> list[MetaProp] | None:
    """The configured ontology-metadata predicates as ``(predicate, label)`` pairs,
    or ``None`` when never configured (callers fall back to the built-in defaults)."""
    return _load_props_catalog(_metadata_props_path())


def save_metadata_props(props: list[MetaProp]) -> None:
    """Persist the ontology-metadata predicate catalog (global, tool-wide)."""
    _save_props_catalog(_metadata_props_path(), props)


def _entity_metadata_props_path() -> Path:
    return _STER_CONFIG_DIR / "entity_metadata_props.json"


def load_entity_metadata_props() -> list[MetaProp] | None:
    """The configured entity-metadata predicates (offered on classes / properties /
    individuals) as ``(predicate, label)`` pairs, or ``None`` when never configured."""
    return _load_props_catalog(_entity_metadata_props_path())


def save_entity_metadata_props(props: list[MetaProp]) -> None:
    """Persist the entity-metadata predicate catalog (global, tool-wide)."""
    _save_props_catalog(_entity_metadata_props_path(), props)


# ── general prefs ─────────────────────────────────────────────────────────────


def _prefs_path() -> Path:
    return _STER_CONFIG_DIR / "prefs.json"


def _load_prefs() -> dict:
    p = _prefs_path()
    if p.exists():
        try:
            return json.loads(p.read_text())
        except Exception:
            pass
    return {}


def _save_prefs(data: dict) -> None:
    p = _prefs_path()
    try:
        existing: dict = {}
        if p.exists():
            existing = json.loads(p.read_text())
        existing.update(data)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(existing, indent=2))
    except Exception:
        pass
