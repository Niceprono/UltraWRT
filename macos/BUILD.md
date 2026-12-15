# Building UltraWRT for macOS

Targets macOS 14 or later. This is an experimental cross-build from Windows x64 with Python 3.14, pip and curl.exe. It is not signed with an Apple Developer ID or notarized. Neither app has been launched on a Mac or validated on hardware.

Use a clean, disposable checkout of the macos-v0.1.0-alpha.1 tag. In the macos directory run `python build.py`. The script downloads Zig, Pillow, the Astral CPython 3.13.18 runtime archives and wheels pinned in wheels.sha256. It compiles both native launchers, packages the apps under dist and checks the archive contents. Use a clean directory because the build downloads and generates large local files. Never add private files to src.

The repository build reuses the files listed in shared.txt from the project root. UltraWRT-macOS-sources.zip is self-contained and includes those files directly. For the tests, use an isolated Python environment with Paramiko and PySide6 Essentials, change to src and run `python -B -m unittest test_app test_network`. Tests use mock network and device responses. They do not exercise a physical modem or the macOS runtime.

Application code is GPL-2.0-only. See LICENSE and NOTICE.md. Bundled third-party components retain their own licenses.
