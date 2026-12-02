---
type: Tool
title: paths
description: 'Where ster keeps its files for the user: settings under ``config_dir()``, caches under ``cache_dir()``.'
code:
- ster/paths.py
---
# paths

Where ster keeps its files for the user: settings under ``config_dir()``, caches under ``cache_dir()``.

`home()` is the one place that asks for the user's home folder, for modules that look at things in it which are not ster's own files (the Applications folder, a `bin` folder on `PATH`); no module outside this one spells `Path.home()` itself.
