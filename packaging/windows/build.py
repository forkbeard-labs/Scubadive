"""Run from the repository root in the locked packaging environment."""

import shutil
import sys
from importlib.metadata import distributions
from pathlib import Path

import PyInstaller.__main__
import tessdata

root = Path(__file__).resolve().parents[2]
windows = root / "packaging/windows"
output = root / "dist/Scubadive"
backend = "win32" if sys.platform == "win32" else "xorg"
options = [
    "--name=Scubadive",
    "--windowed",
    "--onedir",
    "--noconfirm",
    "--noupx",
    "--distpath=dist",
    "--workpath=build",
    "--specpath=build",
    f"--icon={windows / 'Scubadive.ico'}",
    f"--add-data={root / 'src/scubadive/logo.svg'}:scubadive",
    f"--add-data={root / 'tests/fixtures/ocean.png'}:.",
    f"--add-data={Path(tessdata.data_path()) / 'eng.traineddata'}:share/tessdata",
    f"--hidden-import=pynput.keyboard._{backend}",
    f"--hidden-import=pynput.mouse._{backend}",
]
if sys.platform == "win32":
    import tesserocr

    libs = Path(tesserocr.__file__).resolve().parents[1] / "tesserocr.libs"
    options.append(f"--add-binary={libs / '*.dll'}:tesserocr.libs")
PyInstaller.__main__.run([*options, str(windows / "entry.py")])

# Preserve the licenses and notices shipped in the distributions, including native DLLs.
notices = output / "licenses"
shutil.copytree(windows / "licenses", notices)
shutil.copy(root / "LICENSE", output / "LICENSE.txt")
shutil.copy(windows / "Third-party.txt", output)
python_license = Path(sys.base_prefix) / "LICENSE.txt"
if python_license.exists():
    shutil.copy(python_license, notices / "Python.txt")
for dist in distributions():
    for file in dist.files or ():
        if not file.name.lower().startswith(("license", "copying", "notice", "copyright")):
            continue
        if ".." in file.parts or file.is_absolute():
            continue
        source = Path(dist.locate_file(file))
        if source.is_file():
            dest = notices / dist.name / file
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, dest)
