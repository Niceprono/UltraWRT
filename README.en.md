# UltraWRT

[Français](README.md) · [Credits and licenses](NOTICE.md) · [Security](SECURITY.md)

UltraWRT is an independent project for the **Arcadyan AW1000 Ultra** (MediaTek MT6890, Telstra Meteor2). It adds a bilingual cellular status view to LuCI and includes offline tools for exploring the software and reviewing test results.

**Windows x64 · alpha** — [Download](https://github.com/Niceprono/UltraWRT/releases/tag/windows-v0.1.0-alpha.1) · [English guide](windows/README.en.md) · [Source](windows/). Unsigned executable, hardware validation pending. Start by reading device versions. Only A is an installation target. B remains the fallback.

**Mac · alpha** — [Apple Silicon and Intel](https://github.com/Niceprono/UltraWRT/releases/tag/macos-v0.1.0-alpha.1) · [English guide](macos/README.en.md) · [Source](macos/). Requires macOS 14 or later. No Apple notarization. Untested on Mac and modem.

**Linux x86-64 · alpha** — [AppImage](https://github.com/Niceprono/UltraWRT/releases/tag/linux-v0.1.0-alpha.1) · [English guide](linux/README.en.md) · [Source](linux/). Launched in a Debian 13 virtual machine. Hardware tests pending.

## Why UltraWRT?

I started looking into the software on my AW1000 Ultra after reading a review on the product listing. A buyer reported problems with startup and cell locking. One claim in particular caught my attention. The reviewer said the modem’s web API could be accessed without signing in. Before inserting my SIM, I wanted to find out whether that applied to my unit.

I connected the modem to a computer over Ethernet, with no SIM or internet connection. I found the modem’s web service listening on the supplied firmware. That observation alone could not tell me whether the API required authentication or whether it was reachable from the internet. I also found Telnet running and documented its [startup configuration](docs/Constat-Telnet.md) separately.

That’s how UltraWRT started. I wanted to check 5G status locally in French, choose which services to enable and understand each change to the system. I share the source code, results and limitations so other owners can check the findings on their own hardware and contribute.

## Try it offline

Download the source ZIP from GitHub and extract it. Open **Atelier.html** in a browser to explore the package catalogue and simulated LTE and 5G scenarios. **console/Apercu.html** displays a recorded QEMU session. Neither page needs a modem or credentials. *(The remaining files under `console/` archive the macOS in-memory console from the initial Linux 4.19 test and are not required for the Linux 6.12 deployment.)*

## Switch languages

Select **English** or **Français** in the workshop or console header. In the UltraWRT cellular view in LuCI, the selector is next to **Refresh**. Switching keeps the current profile and displayed readings without contacting the modem. LuCI’s other menus use the system translation packages.

Local pages start in the browser language, and the cellular view starts in the LuCI language. French is the fallback. If local storage is available, the page remembers only the language code. Local files and private windows may have separate preferences.

## Hardware status

The [test report](docs/Essais.md) records the move from Linux 6.12.118 to **6.12.122** on OpenWrt **25.12.6** in slot A on one device. The report covers Wi-Fi radio detection, communication with the modem, wired access and LuCI. Cellular data with a SIM, encrypted Wi-Fi and the 2.5 GbE link still need real-world testing.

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
| Startup page freeze | The [upstream build script](https://github.com/dpusta/telstra-5g-modem-2/blob/0138e998ad8baaece079ea65aef85bb8138628c6/openwrt612/build-in-container.sh) checks that files matching `fibo*`, including `fibo_rndis.init`, are absent. Slot A booted successfully. The reported freeze on LuCI’s **System → Startup** page still needs a separate test. |
| Process list | Verify that LuCI’s **Status → Processes** page displays and refreshes the list. |
| Cell Lock | This feature is still unimplemented. The [mobile view](integration/racine/usr/share/rpcd/acl.d/luci-app-telstra-cell.json) has read-only access to modem status. Selecting a band does not lock the modem to a specific cell. |

## Reproducing the build

The [deployment guide (French)](docs/Deploiement-612.md) targets [this upstream revision](https://github.com/dpusta/telstra-5g-modem-2/tree/0138e998ad8baaece079ea65aef85bb8138628c6). The revised hardening script still needs testing with a real image. The complete procedure has yet to be verified on a second device. Keep backups, private keys and logs outside the repository. Stop if any backup check fails.

## License and acknowledgements

Original UltraWRT contributions are licensed under the [GNU General Public License, version 2 only](LICENSE) (`GPL-2.0-only`). Third-party components retain their own notices and licenses.

UltraWRT builds on [dpusta’s Telstra 5G Modem 2 port](https://github.com/dpusta/telstra-5g-modem-2), [OpenWrt](https://openwrt.org/) and [LuCI](https://github.com/openwrt/luci). See [NOTICE.md](NOTICE.md) for provenance and licensing.

Never upload device backups, keys, network captures, account details or unredacted logs to an issue or pull request.
