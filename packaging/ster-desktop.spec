# PyInstaller recipe for the ster desktop app. Run from the repo root:
#     uv run --extra desktop --with pyinstaller pyinstaller packaging/ster-desktop.spec --noconfirm
# macOS: dist/ster.app. Windows: dist/ster/ster.exe (plus dist/ster/ster-console.exe, which the smoke test uses
# because a windowed program has no console to print to). Neither is signed.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, copy_metadata

# Packages that load code or data by name at run time (viz tools by entry point, rdflib plugins, textual's
# stylesheets, textual-serve's page and static files, the web view, the semantic history's diff engine), which static analysis cannot see.
PACKAGES = ("ster", "agent_app", "textual", "textual_serve", "rdflib", "webview", "semanticdiff")

datas, binaries, hiddenimports = [], [], []
for package in PACKAGES:
    try:
        package_datas, package_binaries, package_hidden = collect_all(package)
    except Exception:  # a package this platform does not have (webview's backends differ)
        continue
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden
datas += copy_metadata("ster")  # importlib.metadata finds the `ster.viz_tools` entry points

analysis = Analysis(
    ["entry.py"],
    pathex=["packaging"],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
)
archive = PYZ(analysis.pure)

windowed = EXE(
    archive,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="ster",
    console=False,
)
executables = [windowed]
if sys.platform == "win32":
    executables.append(
        EXE(archive, analysis.scripts, [], exclude_binaries=True, name="ster-console", console=True)
    )

collected = COLLECT(*executables, analysis.binaries, analysis.datas, name="ster")

if sys.platform == "win32":
    # A downloaded zip's DLLs are marked "from the internet"; this lets .NET load them (see dotnet_config.py).
    sys.path.insert(0, str(Path(SPECPATH)))  # SPECPATH: PyInstaller's folder of this spec
    from dotnet_config import write_runtime_configs

    write_runtime_configs(Path(DISTPATH) / "ster", ["ster", "ster-console"])  # DISTPATH: PyInstaller's dist/

if sys.platform == "darwin":
    app = BUNDLE(
        collected,
        name="ster.app",
        bundle_identifier="com.adeo.ster",
        info_plist={
            "CFBundleDisplayName": "ster",
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
        },
    )
