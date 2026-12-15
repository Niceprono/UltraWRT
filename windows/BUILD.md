# Windows x64 · Build from source

**Current development branch.** Build from a clean checkout of the branch to include the new checks and optional signed 6.12.122 kit. Alpha 2 includes these checks. Alpha 1 predates them. The original 6.12.118 path remains the default. The optional build asks for a local kit, a separately authenticated OpenSSH allowed_signers file and the expected full UltraWRT Git revision. See [kernel verification](../docs/Build.md).

The installer is based on UltraWRT 0c1eb13. Application code is GPL-2.0-only. See the repository LICENSE and NOTICE.md. The release asset UltraWRT-source.zip contains the original build tree with its icon, bundled resources and third-party notices. The repository build script stages those resources from this checkout and renders the icon with the application code. Use a clean checkout of the release tag and CPython 3.14.7 x64 on Windows 11.

From the windows directory, in a virtual environment located outside the repository, run the following commands.

    python -m pip install -r requirements.txt
    python -B test_app.py
    python -B build.py ..\..\dist
    ..\..\dist\UltraWRT.exe --self-test

The last command checks startup without opening a connection. Tests use synthetic data. A passing result does not establish hardware compatibility. The standalone source archive instead uses python -m PyInstaller --clean UltraWRT.spec from its extracted root. Keep personal keys, images and backups outside the checkout.
