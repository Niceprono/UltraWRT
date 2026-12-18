# UltraWRT for Mac · 0.1 beta 3

[Français](https://github.com/Niceprono/UltraWRT/blob/desktop-v0.1.0-beta.3/macos/README.md) · [Downloads](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.3) · [Source code](https://github.com/Niceprono/UltraWRT/tree/desktop-v0.1.0-beta.3/macos)

**Beta 3** · The [A/B assistant](../docs/Alpha-3.md) requires a prepared private Desktop bundle. Downloading an update does not authorize installation. The [125a1f9d hardware test](../docs/Essais.md#dashboard-125a1f9d) used a separate manual process.

**Security · [CVE-2026-139281](../SECURITY.md)** — Desktop rebuilt from this branch compiles **Linux 6.12.122** locally by default. A [verified signed kit](../docs/Build.md) for the same version is optional. The published Beta 3 binaries still default to 6.12.118. Avoid that build path. Opening the app does not update the modem.

> **Experimental build for the Arcadyan AW1000 Ultra MT6890 only.** These apps lack Apple notarization. Modem installation through the apps remains unverified. An interrupted write can prevent the modem from booting. For a first evaluation, stop after reading device versions.

## 1. Choose and open the app

Open **About This Mac** from the Apple menu. Check that you have macOS 14 or later and choose one archive.

| Hardware shown | Archive |
| --- | --- |
| Apple M-series chip | [Apple Silicon](https://github.com/Niceprono/UltraWRT/releases/download/desktop-v0.1.0-beta.3/UltraWRT-macOS-Apple-Silicon.zip) |
| Intel processor | [Intel](https://github.com/Niceprono/UltraWRT/releases/download/desktop-v0.1.0-beta.3/UltraWRT-macOS-Intel.zip) |

Archive hashes are listed in `SHA256SUMS.txt` on the prerelease page. Extract the ZIP in Finder and open **UltraWRT.app**. Python is bundled. Detection requires neither Terminal nor Docker.

The apps have no Apple Developer ID signature or notarization. If macOS blocks launch, stop and keep macOS protections enabled. See [Apple’s guidance](https://support.apple.com/en-us/102445).

## 2. Inspect the device without flashing

1. Select **English** before connecting. Changing languages resets the fields. Connect the modem directly to the Mac’s Ethernet port or USB Ethernet adapter. Keep other devices off this link.
2. Choose **Connection → Detect**. Discovery needs local network access if macOS asks. If several adapters appear, select the right port and run detection again.
3. Check the modem’s link-local IPv6 address. If needed, enter its known address starting with `fe80::`. A detected address alone does not establish the device’s identity.
4. For stock B, select **Stock • password**, then **Read SSH key**. Compare the fingerprint with a trusted independent reference. Stop if it is missing or different. Otherwise, check the confirmation box and enter your device’s root password. For A created with UltraWRT, select the matching private folder and **UltraWRT • key A**.
5. Click **Read versions and slots**. Check the active slot, OpenWrt version, revision, Linux kernel and radio firmware if available. The A and B cards show the expected layout. They do not identify the software installed on the inactive slot.

**You can close the app here.** Inspection does not start an installation.

## 3. Back up from B

Choose **Private folder** on an encrypted local APFS volume outside iCloud and other sync services. Allow at least 18 GiB free for the backup plus extra space for Docker. In **Backup**, create a copy in a new folder. The app compares hashes for 51 partitions, boot0, boot1 and both GPT regions. A live partition may change while being copied. Stop if any hash differs.

Click **Verify all 55 files**. Keep a second private copy and export LuCI settings separately. Never share keys or images. The backup does not guarantee automatic recovery.

## 4. Experimental build and installation

- **Images** requires Apple Command Line Tools, Docker Desktop running, Internet access and separately supplied compatible SDK keys. Disconnect the modem while building. Click **Check tools**, select your SDK key directory and choose **Build and sign**. This downloads and executes dpusta’s upstream code. It targets OpenWrt 25.12.6 with Linux 6.12.122. Signing applies to the modem boot image.
- **Installation** targets A only, on p26 and p28. B stays protected. Reconnect the modem, verify its key, check local images and run the RAM transfer test. A successful simulation does not establish that the device will boot. Do not write without a recovery plan, stable power and a verified backup. Writing also changes boot metadata on p1. If the resulting state is unclear, do not reboot or retry blindly.
- **Startup** lets you detect the device again in A key mode after a trial boot, check services and open LuCI through an SSH tunnel. Verify actual operation before making A permanent. Reactivating B changes boot selection without restoring the previous contents of A. Close the app to stop the tunnel.
