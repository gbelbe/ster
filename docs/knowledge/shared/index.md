# Shared

Used by every layer, belongs to none: file locations, the one prompt, optional-package guards.

- [__init__](init-py.md): ster — interactive SKOS taxonomy editor CLI.
- [_version](version-py.md): The installed version of ster, and the check that tells the user a newer release exists on PyPI (skipped when STER_NO_UPDATE_CHECK is set).
- [ask](ask-py.md): The one place ster asks the user a question on the command line.
- [branding](branding-py.md): Shared branding constants for the pages ster generates.
- [dependencies](dependencies-py.md): A package ster can run without, and the words for when something needs it.
- [paths](paths-py.md): Where ster keeps its files for the user: settings under ``config_dir()``, caches under ``cache_dir()``.
- [rdf_files](rdf-files-py.md): Which files ster reads as RDF, and the RDF files directly inside one folder.
