# UltraWRT · Windows guide · 0.1 beta 3

[Français](https://github.com/Niceprono/UltraWRT/blob/desktop-v0.1.0-beta.3/windows/README.md) · [Source](https://github.com/Niceprono/UltraWRT/tree/desktop-v0.1.0-beta.3/windows) · [GitHub Releases](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.3)

**Beta 3** · The [A/B assistant](../docs/Alpha-3.md) requires a prepared private Desktop bundle. Downloading an update does not authorize installation. The [125a1f9d hardware test](../docs/Essais.md#dashboard-125a1f9d) used a separate manual process.

**Security · [CVE-2026-139281](../SECURITY.md)** — Desktop rebuilt from this branch compiles **Linux 6.12.122** locally by default. A [verified signed kit](../docs/Build.md) for the same version is optional. The published Beta 3 binaries still default to 6.12.118. Avoid that build path. Opening the app does not update the modem.

> **Unsigned prototype, not tested on hardware.** Start with version inspection. This application can write to the device and may brick it. Do not use it on a device you cannot afford to lose. Testing does not guarantee recovery. No telemetry. Never share the private folder.

Download UltraWRT.exe from the GitHub prerelease. Only the Arcadyan AW1000 Ultra MT6890 (Telstra Meteor2) is targeted. Opening the app requires neither Python nor terminal commands. Compare the SHA-256 of the executable with SHA256SUMS.txt. If Windows blocks it, stop and verify its origin.

## First connection

1. Launch UltraWRT.exe. Select English before connecting. Switching languages resets the session. Choose a local, encrypted NTFS folder outside cloud sync.
2. Use an isolated direct Ethernet link. Click Detect, choose the correct adapter and repeat Detect if necessary. A link-local IPv6 address can also be entered manually. A detected neighbor is not proof of identity.
3. For stock B, compare the ECDSA fingerprint against a trusted independent reference before entering the device's root password. Stop if unavailable or mismatched. Passwords are not stored on disk. For A built with this app, select the matching backup folder and A key mode.
4. Read the OpenWrt, kernel and radio versions. Missing fields are unavailable on this firmware. The A/B cards show the expected layout, not the inactive slot's installed version.

Choose **Connection → Detect → Read SSH key**. After verifying the fingerprint, choose **Read versions and slots**. For an initial evaluation, stop here. Detection and backup do not require WSL.

## Backup and experimental installation

Have a recovery plan before writing. A successful simulation does not prove that the modem will boot.

5. Backup creates a timestamped subfolder. It compares 51 partitions, boot0, boot1 and both GPT regions. Allow at least 18 GiB free plus build space. Live partitions may change. A mismatch stops the operation. Keep a second private copy and export LuCI settings separately. Automatic restoration is not provided.
6. Images requires a WSL 2 distro named Ubuntu and Docker Desktop with Ubuntu integration. See Help for links. The Ubuntu tools button runs apt as root inside the distro. Use a dedicated distro, Internet access, free container storage and separately supplied matching SDK keys. No SDK keys or vendor images included. Disconnect the modem during the build. The app downloads and runs dpusta sources pinned to 0138e998 targeting Linux 6.12.122. The full build and ARM64 emulation remain untested.
7. A targets p26 and p28. B is protected on p39/p40/p41. This port requires p28. Simulation transfers images to RAM and compares hashes. Installation requires additional confirmation and changes boot metadata in p1. Do not remove power. If state is uncertain, do not reboot or retry blindly.
8. After a trial use A key mode to check boot health and open a LuCI tunnel. Verify services manually before committing. Return to B changes boot selection from A without restoring previous A data. The tunnel stays open until exit. Generated keys have no passphrase. Keep them on encrypted storage.
