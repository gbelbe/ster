"""``ster.tui`` — the Textual ontology browser & editor (the "New-TUI").

A modern, mouse- and keyboard-driven tree browser/editor for taxonomies, reached
via ``ster show`` or the home-screen menu. It reuses the store (through ports) + the model
and renders through Textual; pure view-model adapters live in :mod:`ster.tui.data`
(no Textual import) so they stay terminal-free and easily testable.

This package imports nothing of its own: the entry points (``launch``,
``launch_file``, ``launch_endpoint``) live in :mod:`ster.tui._launch`, so
importing any one TUI module does not pull the whole app in.
"""
