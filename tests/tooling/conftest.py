"""The tooling brick takes nothing from the root conftest.

Its tests run the scripts under ``scripts/`` on small projects built in ``tmp_path``. Run alone, with
``pytest tests/tooling --confcutdir=tests/tooling``, they pass without it.
"""
