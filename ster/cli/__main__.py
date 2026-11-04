"""Enables `python -m ster.cli`: the same start as `ster`, through the composition root."""

from __future__ import annotations

from ..compose import main

if __name__ == "__main__":
    main()
