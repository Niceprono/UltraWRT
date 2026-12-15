# SPDX-License-Identifier: GPL-2.0-only
"""Test the actual backport after patching, with no modem or kernel access."""
from pathlib import Path
import subprocess
import sys
import tempfile

drivers = Path(sys.argv[1]) / "kernel-port/backport/drivers"
mtk = drivers / "misc/mediatek"
pcie = (drivers / "pci/controller/pcie-mediatek-gen3.c").read_text()
for name in ("port_tmp", "power_on_pcie", "power_off_pcie"):
    if name in pcie:
        sys.exit(f"Unsafe PCIe test code returned: {name}")
for name in ("mtk_pcie_power_up(port)", "mtk_pcie_power_down(port)"):
    if name not in pcie:
        sys.exit(f"Missing normal PCIe path: {name}")

fsm = mtk / "eccci/fsm"
for version, label in ((2, "MD_EX_PL_UNDEF"), (3, "MD_EE_CASE_WDT"), (5, "MD_EE_CASE_WDT")):
    dump = (fsm / f"mdee_dumper_v{version}.c").read_text()
    if "fallthrough;\n\tcase " + label + ":" not in dump:
        sys.exit(f"Check exception handling v{version}")

ioctl = (fsm / "ccci_fsm_ioctl.c").read_text()
start = ioctl.index("case CCCI_IOC_DL_TRAFFIC_CONTROL:")
case = ioctl[start:ioctl.index("break;", start) + len("break;")]
test = r"""
#include <errno.h>
#include <string.h>
#define CCCI_IOC_DL_TRAFFIC_CONTROL 1
#define CCCI_ERROR_LOG(...) ((void)0)
#define __user
static unsigned long copy_from_user(void *dst, const void *src, size_t n)
{
    if (!src) return n;
    memcpy(dst, src, n);
    return 0;
}
static int control(const unsigned int *arg)
{
    unsigned int data;
    int ret = -1;
    switch (CCCI_IOC_DL_TRAFFIC_CONTROL) {
""" + case + r"""
    }
    return ret;
}
int main(void)
{
    unsigned int values[] = {0, 1, ~0U};
    if (control(NULL) != -EFAULT) return 1;
    for (unsigned int i = 0; i < 3; ++i)
        if (control(&values[i]) != 0) return 2;
    return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / "control"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-x", "c",
                    "-", "-o", binary], input=test, text=True, check=True)
    subprocess.run([binary], check=True)
print("PCIe, exception paths and CCCI traffic control OK")
