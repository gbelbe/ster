"""The .NET settings file a Windows build ships beside each of its executables.

A zip downloaded from the internet leaves every file in it marked "from the internet", and .NET
Framework refuses to load a marked DLL. The window needs pythonnet's ``Python.Runtime.dll``, so a freshly
unzipped build crashed at start until the person ran ``Unblock-File`` on the folder. With this setting
beside the executable, .NET loads the marked DLLs.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

CONFIG_XML = """<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <runtime>
    <loadFromRemoteSources enabled="true"/>
  </runtime>
</configuration>
"""


def write_runtime_configs(folder: Path, executables: Iterable[str]) -> list[Path]:
    """Write ``<name>.exe.config`` into *folder* for each executable name; return the files written."""
    written = []
    for name in executables:
        path = folder / f"{name}.exe.config"
        path.write_text(CONFIG_XML, encoding="utf-8")
        written.append(path)
    return written
