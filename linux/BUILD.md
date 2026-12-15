# UltraWRT Desktop · Linux build and verification

**Current development branch.** Build from a clean checkout of the branch to include the new checks and optional signed 6.12.122 kit. Alpha 2 includes these checks. Alpha 1 predates them. The original 6.12.118 path remains the default. The optional build asks for a local kit, a separately authenticated OpenSSH allowed_signers file and the expected full UltraWRT Git revision. See [kernel verification](../docs/Build.md).

Target: x86-64 GNU/Linux with glibc 2.34 or newer, X11 or XWayland. The alpha was packaged with squashfs-tools 4.7.5. It includes the [AppImage type 2 runtime](https://github.com/AppImage/type2-runtime/tree/fedfad5), [CPython 3.13.18](https://github.com/astral-sh/python-build-standalone/releases/tag/20261211), PySide6 Essentials 6.8.3 and Paramiko. See wheels.sha256 for the exact distributions. The desktop application code is GPL-2.0-only. Bundled software retains its own licenses. See LICENSE and NOTICE.md at the source root.

## Build

Use a clean checkout. From the linux directory, with Python 3.11 or later and a recent mksquashfs supporting tar input, run the following commands. Use a fresh output directory outside the checkout. No device or credentials are needed.

    python3 build.py ../../linux-dist
    ../../linux-dist/UltraWRT-x86_64.AppImage --self-test

The builder checks download hashes and stops on any mismatch. The upstream continuous runtime URL changes over time. To rebuild after it changes, supply the original runtime file in the output directory before building. Its 944632 bytes can be copied from the beginning of a verified release AppImage. The expected runtime SHA-256 is pinned in build.py. MKSQUASHFS can select a specific executable.

## Tests

Run the following commands from linux/src in an isolated environment containing PySide6 Essentials and Paramiko.

    QT_QPA_PLATFORM=offscreen python3 -B -m unittest test_app test_network

Unit tests use synthetic data. The AppImage self-test renders the six views, changes language, checks the protected B controls and exercises the worker thread without opening a network connection. For a system without FUSE, use the runtime option --appimage-extract-and-run before --self-test.

## Validation limits

The alpha started under Xvfb on a Debian 13 virtual system with a Linux 6.12 x86-64 kernel. The non-root graphical test used the FUSE 2 helper. Mounting with FUSE 3 failed in the minimal VM. Extraction mode worked under X11 and offscreen. No physical modem was attached. This does not validate firmware creation, partition writes, boot or recovery.
