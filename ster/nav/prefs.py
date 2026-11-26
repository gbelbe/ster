"""Language and general preference persistence for the TUI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

from ster import paths
from ster.metadata_coverage import MetaProp
from ster.project import _git_root

_STER_CONFIG_DIR: Final = paths.config_dir()

# ── per-project settings ──────────────────────────────────────────────────────
# A display language and the configured languages belong to the project the files are in: the git repository's
# root, else the folder they are in. Files split over subfolders share them, and no one file stands for the
# others. An earlier version kept them per file: that entry is still read when the project has none, and saving
# replaces it.


def _folder_key(file_path: Path) -> str:
    """What a per-project setting is kept under: the root of the repository *file_path* is in, else its folder."""
    folder = file_path.resolve().parent
    return str(_git_root(folder) or folder)


def _read_store(store: Path) -> dict:
    """The settings kept in *store*; empty when there are none or they cannot be read."""
    try:
        return json.loads(store.read_text()) if store.exists() else {}
    except Exception:
        return {}


def _setting_for(store: Path, file_path: Path) -> object | None:
    """The project's setting for *file_path*, else the one an earlier version kept for the file itself."""
    data = _read_store(store)
    return data.get(_folder_key(file_path), data.get(str(file_path.resolve())))


def _save_setting(store: Path, file_path: Path, value: object) -> None:
    """Keep *value* for the project of *file_path*, dropping the file's own earlier entry (best effort)."""
    try:
        data = _read_store(store)
        data.pop(str(file_path.resolve()), None)
        data[_folder_key(file_path)] = value
        store.parent.mkdir(parents=True, exist_ok=True)
        store.write_text(json.dumps(data, indent=2))
    except Exception:
        pass


# ── lang persistence ──────────────────────────────────────────────────────────


def _lang_prefs_path() -> Path:
    return _STER_CONFIG_DIR / "lang_prefs.json"


def _load_lang_pref(file_path: Path) -> str | None:
    value = _setting_for(_lang_prefs_path(), file_path)
    return value if isinstance(value, str) else None


def _save_lang_pref(file_path: Path, lang: str) -> None:
    _save_setting(_lang_prefs_path(), file_path, lang)


# ── configured languages (per project) ────────────────────────────────────────
# The set of language codes the user authors in — drives how many label / prefLabel
# / comment fields language-dependent create flows offer.


def _configured_langs_path() -> Path:
    return _STER_CONFIG_DIR / "configured_langs.json"


def load_configured_langs(file_path: Path) -> list[str]:
    """Return the configured language codes for the project of *file_path* (empty if unset)."""
    value = _setting_for(_configured_langs_path(), file_path)
    return [str(code) for code in value] if isinstance(value, list) else []


def save_configured_langs(file_path: Path, langs: list[str]) -> None:
    """Persist the configured language codes for the project of *file_path*."""
    _save_setting(_configured_langs_path(), file_path, langs)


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
