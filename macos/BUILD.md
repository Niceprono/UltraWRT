# Building UltraWRT for macOS

**Current development branch.** Build from a clean checkout of the branch to include the new checks and optional signed 6.12.122 kit. Alpha 2 includes these checks. Alpha 1 predates them. The original 6.12.118 path remains the default. The optional build asks for a local kit, a separately authenticated OpenSSH allowed_signers file and the expected full UltraWRT Git revision. See [kernel verification](../docs/Build.md).

Targets macOS 14 or later. These experimental builds lack Apple Developer ID signing and notarization. The Apple Silicon self-test exercises the packaged UI and resources. It does not validate router installation or the Intel archive.

## Native Apple Silicon

Use an isolated, disposable copy of the full repository, Apple Command Line Tools and a native Python 3.13 environment with Pillow 13.0.0. Run these commands from the macos directory. Keep the extracted app outside the repository.

```sh
python3.13 -B build.py --native-arm64
testdir=$(mktemp -d)
ditto -x -k dist/UltraWRT-macOS-Apple-Silicon.zip "$testdir"
"$testdir/UltraWRT.app/Contents/MacOS/UltraWRT" --self-test
```

Use `python3.13 -B build.py --apple-clang` to package both Apple Silicon and Intel on an Apple Silicon Mac. The build uses Apple Clang and checks the pinned ARM64 runtime and wheels. The self-test exits with status zero on success. A running instance can block the test. Never use a device or real credentials for this check.

## Cross-build on Windows x64 or Linux

Use a clean, disposable checkout. In the macos directory run `python build.py`. The script downloads Zig, Pillow, the Astral CPython 3.13.18 runtime archives and wheels pinned in wheels.sha256. It compiles both native launchers, packages the apps under dist and checks the archive contents. Use a clean directory because the build downloads and generates large local files. Never add private files to src.

The repository build reuses the files listed in shared.txt from the project root. UltraWRT-macOS-sources.zip is self-contained and includes those files directly. For the tests, use an isolated Python environment with Paramiko and PySide6 Essentials, change to src and run `python -B -m unittest test_app test_network`. Tests use mock network and device responses. They do not exercise a physical modem or the macOS runtime.

Application code is GPL-2.0-only. See LICENSE and NOTICE.md. Bundled third-party components retain their own licenses.
