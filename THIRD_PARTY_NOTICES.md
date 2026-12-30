# Third-party notices

UE 续航's own source code is licensed under the MIT License (see `LICENSE`).
The portable Windows app bundles third-party runtimes and libraries. This file
is a summary; the corresponding license texts are in `licenses/` or at the
linked upstream projects.

## Qt / PySide6 (LGPL-3.0)

- **PySide6 Essentials 6.11.1** and **Qt 6.11.1** (Qt Core, Qt Gui, Qt Widgets,
  Qt Network, Qt Svg and plugins).
- License: GNU Lesser General Public License v3.0 (LGPL-3.0); Qt/PySide6 are also
  available under GPL-3.0 or a commercial license.
- The Qt libraries are bundled as replaceable dynamic-link libraries (DLLs).
  Their source is available from <https://code.qt.io/> and
  <https://code.qt.io/cgit/pyside/pyside-setup.git/>.
- Full texts: `licenses/LGPL-3.0.txt`, `licenses/GPL-3.0.txt`.

## Python

- **Python 3.12** runtime (PSF License). Full text: `licenses/PYTHON-3.12.txt`.

## Python packages bundled in the native app

- **Pillow** — HPND License — <https://python-pillow.org/>
- **requests** — Apache License 2.0 — <https://requests.readthedocs.io/>
- **urllib3** — MIT — <https://urllib3.readthedocs.io/>
- **certifi** — Mozilla Public License 2.0 — <https://certifiio.readthedocs.io/>
- **charset-normalizer** — MIT — <https://github.com/Ousret/charset_normalizer>
- **idna** — BSD-3-Clause — <https://github.com/kjd/idna>
- **tomlkit** — MIT — <https://github.com/sdispater/tomlkit>
- **shiboken6** — LGPL-3.0/GPL-3.0/commercial (PySide6 binding support)

## Build tool

- **PyInstaller** — GPL-2.0-or-later with a special exception for bootloader
  distribution — <https://pyinstaller.org/>

## Codex plugin dependencies (not required by the native app)

- **pystray** (MIT) — optional tray implementation used by the Python server
- **tomlkit** (MIT), **requests** (Apache-2.0), **Pillow** (HPND)

Unused transitive packages are excluded from the native bundle (for example
numpy, cryptography, bcrypt, psutil, PyYAML, chardet, tkinter, Qt Qml/Quick/
Pdf/OpenGL/WebEngine). If you redistribute the Codex plugin separately, include
the notices and license texts for the packages your distribution actually
contains.
