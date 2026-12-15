# SPDX-License-Identifier: GPL-2.0-only
"""Check a *built* 6.12.122 tree and run a host-side GRO regression harness."""

import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile

MTK = "drivers/misc/mediatek/"
DRIVER = MTK + "ccmni/ccmni.c"
API = "include/net/gro.h"
# Only extract C from the exact post-apply.py sources reviewed for this profile.
PINS = {
    DRIVER: "4a1712378b189dcdd035a74762171aa522b825526ef3abfd27a503092e6787b0",
    API: "0faad12906f72e971be62d23dfa7849f129a09f6ce915c9524b9340b50c5aab1",
    MTK + "ccmni/ccmni.h": "d0baf38c1bd42a9ba21774df2ab898bb7fc1d92c8141e39ad464fe17e6b119ac",
    MTK + "eccci/hif/ccci_hif_dpmaif.c": "1fb7633df8b2f3669b71acf5fe3b2aca34c29aa58e2b0fee403da6c8b7bd8286",
    MTK + "eccci/port/port_net.c": "798386839863e557fba92951d05fa5fc081f1b0db40cf62373e0b0370860fb24",
    MTK + "eccci/port/port_proxy.c": "1e2e300f1ed17200d1ffb5420f93d3f65df70f3b8d194fd7de451960ecbf86c2",
    "net/core/gro.c": "b76ced942969bde2cbab6339004a911f42d501b575daa2f9ab5d6d3dfb13f1fa",
    "net/core/dev.c": "520588c36992e3d554a5730c3afff8142fa4c1fb894101dd1ae575d0a8d03fb5",
    "net/core/hotdata.c": "f5b4fc068d788372c1f942b5db131b9ad08c9c8b850ba1f512a49469767964a2",
    "arch/arm64/boot/dts/mediatek/mt6890-meteor2.dts":
        "38a2ae9418aadbb3b5068e810cc9394a589ea6ab39968c9d40f252c7c4dce986",
}


def check_sources(tree):
    checked = {}
    for name, expected in PINS.items():
        data = (tree / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise SystemExit(f"Review required: unexpected source {name}")
        checked[name] = data.decode()
    config = set((tree / ".config").read_text().splitlines())
    required = {"CONFIG_MTK_NET_CCMNI=y", "CONFIG_MTK_ECCCI_DRIVER=y",
                "CONFIG_MTK_ECCCI_C2K=y", 'CONFIG_MTK_ECCCI_PLATFORM="mt6890"',
                "CONFIG_ARM64=y", "# CONFIG_MTK_ECCCI_CLDMA is not set"}
    if required - config or "CONFIG_MTK_TINYSYS_MEDMCU_SUPPORT=y" in config:
        raise SystemExit("Unexpected CCMNI or CCCI configuration")
    return checked


def check_calls(tree, name, calls):
    # GCC may inline differently. Check for the external calls, not offsets.
    relocs = subprocess.check_output(["readelf", "-rW", tree / name], text=True)
    for symbol, minimum in calls.items():
        if len(re.findall(r"R_AARCH64_(?:CALL|JUMP)26\s+\w+\s+" + symbol + r"\b", relocs)) < minimum:
            raise SystemExit(f"Missing ARM64 call(s): {name} -> {symbol}")


def section(text, begin, end):
    start = text.index(begin)
    return text[start:text.index(end, start)]


def exercise(sources):
    driver = sources[DRIVER]
    pieces = {
        "batch": section(sources[API], "static inline void gro_normal_list(",
                         "/* This function is the alternative"),
        "timer": section(driver, "static void ccmni_gro_flush(", "#endif"),
        "receive": section(driver.split("if (ccmni_is_skb_gro(skb)) {")[1],
                           "preempt_disable();", "} else {"),
        "flush": section(driver.split("case RX_FLUSH:")[1], "preempt_disable();", "break;"),
    }
    source = Path(__file__).with_name("test_kernel_gro.c.in").read_text()
    for name, part in pieces.items():
        source = source.replace("@" + name + "@", part)
    with tempfile.TemporaryDirectory() as directory:
        exe = Path(directory) / "check"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-x", "c", "-", "-o", exe], input=source, text=True, check=True)
        subprocess.run([exe], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path, help="prepared and compiled Linux 6.12.122 tree")
    tree = parser.parse_args().tree.resolve(strict=True)
    sources = check_sources(tree)
    check_calls(tree, MTK + "ccmni/ccmni.o",
                {"napi_gro_receive": 1, "napi_gro_flush": 2, "netif_receive_skb_list_internal": 2})
    check_calls(tree, MTK + "eccci/hif/ccci_hif_dpmaif.o",
                {"ccci_port_recv_skb": 1, "ccci_port_queue_status_notify": 1})
    exercise(sources)


if __name__ == "__main__":
    main()
