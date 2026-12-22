# UltraWRT

[Français](README.md) · [Credits and licenses](NOTICE.md) · [Security](SECURITY.md)

UltraWRT is an independent project for the **Arcadyan AW1000 Ultra** (MediaTek MT6890, Telstra Meteor2). It adds a bilingual cellular status view to LuCI and includes offline tools for exploring the software and reviewing test results.

**Security · [uhttpd advisory GHSA-788h-w5m4-j5xv](SECURITY.md)** — Images built so far, including with Desktop Beta 4, use OpenWrt 25.12.6 and must be rebuilt with **25.12.7**.

**Security · [CVE-2026-139281](SECURITY.md)** — Desktop Beta 4 compiles **Linux 6.12.122** locally by default. A [verified signed kit](docs/Build.md) for the same version is optional. The published Beta 3 binaries still default to 6.12.118. Avoid that build path.

**[Desktop 0.1.0 Beta 4](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.4)** · [A/B assistant](docs/Alpha-3.md). Install a prepared private build or retrieve a signed, encrypted update from a private GitHub repository. Downloading leaves installation disarmed. The desktop installer remains experimental.

## Beta 6 in development

**LuCI → Mobile** adds [carrier diagnostics](docs/MIPC.md) for SIM and carrier challenges, registration and data connectivity. One accepted SIM does not prove the device is unlocked. **Desktop → Backup** can [export and verify both device-specific Wi-Fi calibrations](docs/WiFi-calibration.md#english-quick-guide) from slot A. Off-device tests only. Beta 4 downloads do not include these features.

[Post-Beta 5 validation](docs/Release-readiness.md#english) · [Local device report](docs/Selftest.md) · [A/B slots](docs/Slots.md)

## Beta 5 in development · UltraWRT Shield

[Shield](docs/Shield.md) adds local DNS filtering to Easy and Pro modes. Choose Standard, Strict or Family, set domain exceptions and pause for 15 minutes. Filtering, daily updates and in-memory history are off by default. [AdGuard Home](docs/AdGuard.md) remains an advanced option with separate SSH setup.

DNS and LuCI testing has been off-device. The Beta 4 downloads below do not include Shield. Run `python3 -IB tools/dashboard-demo.py ../shield.html --shield` and open the generated offline demo to try the controls without changing the router.

## 4G and 5G dashboard on the AW1000 Ultra

On one AW1000 Ultra, [build 125a1f9d](docs/Essais.md#dashboard-125a1f9d) booted automatically on A with all nine LuCI tabs working. Recovery slot B remained unchanged across the reboot. After a deliberate loss of the mobile IPv4 route, the WAN supervisor recovered on a new CCMNI interface in 29 seconds. DNS and HTTPS worked again. A separate radio trial reached 5G NSA on n8 with LTE B3. Cell locking and long-term reliability still need testing.

Open **LuCI → Network → UltraWRT** for a bilingual dashboard. It offers two views. **Easy mode**, the default, includes overview, mobile, placement, Wi-Fi, system, SMS and Shield. **Pro mode** adds radio, local network, statistics and captures. Other advanced settings stay in classic LuCI. Trial requests use a separate write permission. Local SSH diagnostics and temporary radio trials have separate safeguards. The pinned port already drains the CCMNI receive list. The [Beta 2 notes](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.2) cite one 5G NSA test where the CAKE profile halved p95 latency. This does not guarantee a gain on another network.

The Captures tab compares LTE and NR serving cells in saved ECELL frames and includes an experimental CAINFO carrier viewer. Imported data stays in browser memory. See [the dashboard notes](docs/Dashboard.md).

[Installation](docs/Installation.md) · [Recovery](docs/Recovery.md) · [Security](docs/Security.md) · [Hardware tests](docs/Hardware-validation.md) · [Dashboard](docs/Dashboard.md) · [Mobile](docs/Mobile.md) · [Networking](docs/Network.md) · [Extensions](docs/Extensions.md) · [Architecture](docs/Architecture.md) · [CCMNI](docs/CCMNI.md) · [Benchmarks](docs/Performance.md) · [Build and signatures](docs/Build.md) · [Roadmap](docs/Roadmap.md). The detailed engineering notes are in French.

## Desktop downloads · Beta 4

Beta 4 bundles the LuCI sources for private builds. No flashable image is included.

### New in Beta 4

- **Kernel** — Desktop builds Linux 6.12.122 in Docker by default. A signed local kit can still be used to skip kernel compilation.
- **IPv6 security** — the build checks the kernel version and Netfilter reassembly source digest after patching. Packaging also checks the image, configuration and three Wi-Fi module versions.
- **Migration** — the assistant can recognize an existing 6.12.118 installation for an upgrade. It rejects that version as a target. [Read the precautions](SECURITY.md).

### Already in Beta 3

- **Easy and Pro modes** — Easy mode, the default, keeps the essentials. Pro mode shows every setting.
- **Wi-Fi from LuCI** — name, password, country and Wi-Fi off after a simple confirmation. Settings that can cut Internet access still require unlocking from the console.
- **Mobile** — SMS inbox, APN and roaming settings, DMZ and scheduled maintenance.
- **Desktop** — a button opens the Radio & Perf console for two minutes. On Windows, the private folder permission check works in any system language.
- **Fixes** — repaired mobile page, correct display of SMS and of Wi-Fi names containing spaces.

### Already in Beta 2

- **Radio** — 4G and 5G bands, network mode, 5G SA/NSA option, carrier aggregation and cell locking, as a temporary trial or a saved setting.
- **Monitoring** — carrier aggregation and EN-DC status, RSRP and SINR charts for 4G and 5G, 834 operators recognised offline.
- **Performance** — three `ultra-tune` profiles (balanced, throughput, low latency) and a latency test.
- **Reliability** — detection of stalled mobile connections that send without receiving.

**Windows x64 · beta 4** — [Download](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.4) · [English guide](windows/README.en.md) · [Source](windows/). Unsigned executable, hardware validation pending. Start by reading device versions. Only A is an installation target. B remains the fallback.

**Mac · beta 4** — [Apple Silicon and Intel](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.4) · [English guide](macos/README.en.md) · [Source](macos/). Requires macOS 14 or later. No Apple notarization. Device installation through the app is unverified.

**Linux x86-64 · beta 4** — [AppImage](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.4) · [English guide](linux/README.en.md) · [Source](linux/). First alpha launched in a Debian 13 virtual machine. Hardware tests pending.

## Why UltraWRT?

I started looking into the software on my AW1000 Ultra after reading a review on the product listing. A buyer reported problems with startup and cell locking. One claim in particular caught my attention. The reviewer said the modem’s web API could be accessed without signing in. Before inserting my SIM, I wanted to find out whether that applied to my unit.

I connected the modem to a computer over Ethernet, with no SIM or internet connection. I found the modem’s web service listening on the supplied firmware. That observation alone could not tell me whether the API required authentication or whether it was reachable from the internet. I also found Telnet running and documented its [startup configuration](docs/Constat-Telnet.md) separately.

That’s how UltraWRT started. I wanted to check 5G status locally in French, choose which services to enable and understand each change to the system. I share the source code, results and limitations so other owners can check the findings on their own hardware and contribute.

## Try it offline

Download the source ZIP from GitHub and extract it. Open **Atelier.html** in a browser to explore the package catalogue and simulated LTE and 5G scenarios. **console/Apercu.html** displays a recorded QEMU session. Neither page needs a modem or credentials. *(The remaining files under `console/` archive the macOS in-memory console from the initial Linux 4.19 test and are not required for the Linux 6.12 deployment.)*

## Switch languages

Select **English** or **Français** in the workshop or console header. In the UltraWRT cellular view in LuCI, the selector is next to **Refresh**. Switching keeps the current profile and displayed readings without contacting the modem. LuCI’s other menus use the system translation packages.

Local pages start in the browser language, and the cellular view starts in the LuCI language. French is the fallback. The browser may retain your language and up to twelve placement summaries that you choose to save. Traffic history stays in page memory. Local files and private windows may have separate preferences.

## Hardware status

The [test report](docs/Essais.md) records the move from Linux 6.12.118 to **6.12.122** on OpenWrt **25.12.6** in slot A on one device. The report covers Wi-Fi radio detection, communication with the modem, wired access and LuCI. With a SIM, an LTE session passed DNS and HTTPS checks, recovered after one deliberate route loss, and 5G NSA was observed. Long-term cellular stability, cell locking, encrypted Wi-Fi and the 2.5 GbE link still need real-world testing.

**Experimental hardware support.** This repository distributes source files and patches. Flashing the wrong image can make the device unbootable. The standard AW1000 uses different hardware. A successful return to slot B on one unit does not guarantee recovery on another unit. Read the [French deployment notes](docs/Deploiement-612.md) before considering any hardware changes.

## Security improvements

The [hardware tests](docs/Essais.md) cover **UltraWRT in slot A** on one AW1000 Ultra. Slot B retains the [originally supplied system](docs/UltraWRT-comparaison-AB.md) for recovery. Booting B also restores its services, including Telnet.

### Fixes verified on this device

| Check | Result |
| --- | --- |
| Telnet | The [service running on the supplied firmware](docs/Constat-Telnet.md) was absent during the initial slot A test. |
| SSH | Dropbear accepted Ed25519 keys only on the local `br-lan` network. Password authentication was disabled. |
| LuCI administration | The web server listened only on `127.0.0.1:80`. Access from a computer was verified through an SSH tunnel. |

These three checks were recorded during the initial Linux 6.12.118 installation. **They still need to be repeated on 6.12.122.** On that version, the [kernel patch](integration/UltraWRT-6.12.122.patch) addresses a FORTIFY warning in the CCCI clock message. No FORTIFY warning appeared during the recorded boot.

### Reported issues and remaining checks

| Topic | Status and next check |
| --- | --- |
| Modem API · TCP 10240 | The service was listening on the supplied firmware. A buyer reported that it required no authentication. This remains unconfirmed. Check whether the service is present on A and, if so, which access restrictions apply. |
| Wi-Fi · CVE-2025-20654 | Signed `mt76` and `mt7915e` drivers loaded on 6.12.122. Check whether the affected components are present before drawing a conclusion about this CVE. |
| Startup page freeze | The [upstream build script](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7b23443897ffd5282b7848933e825eb063/openwrt612/build-in-container.sh) checks that files matching `fibo*`, including `fibo_rndis.init`, are absent. Slot A booted successfully. The reported freeze on LuCI’s **System → Startup** page still needs a separate test. |
| Process list | Verify that LuCI’s **Status → Processes** page displays and refreshes the list. |
| Cell Lock | The **Radio** panel selects LTE and NR bands or a channel and PCI. A single-use console approval gates temporary trials. The Beta 2 notes report validation on real hardware. The test report does not describe it yet. Check it on other devices and over time. |

## Reproducing the build

The [deployment guide (French)](docs/Deploiement-612.md) targets [this upstream revision](https://github.com/dpusta/telstra-5g-modem-2/tree/03986f7b23443897ffd5282b7848933e825eb063). The revised hardening script still needs testing with a real image. The complete procedure has yet to be verified on a second device. Keep backups, private keys and logs outside the repository. Stop if any backup check fails.

## License and acknowledgements

Original UltraWRT contributions are licensed under the [GNU General Public License, version 2 only](LICENSE) (`GPL-2.0-only`). Third-party components retain their own notices and licenses.

UltraWRT builds on [dpusta’s Telstra 5G Modem 2 port](https://github.com/dpusta/telstra-5g-modem-2), [OpenWrt](https://openwrt.org/) and [LuCI](https://github.com/openwrt/luci). See [NOTICE.md](NOTICE.md) for provenance and licensing.

Never upload device backups, keys, network captures, account details or unredacted logs to an issue or pull request.
