#!/usr/bin/env python3
"""cnss_fix618.py: stop cnss2 from failing the whole system suspend on 6.18.

OnePlus 13 (PJZ110, ColorOS 17.0.1.202, kernel 6.18.67 port test-86) measured
40.5% of suspend attempts failing; every failure traced to

    cnss_pci 0000:01:00.0: PM: dpm_run_callback(): cnss_pci_suspend [cnss2] returns -11

cnss_pci_suspend() returns -EAGAIN from three places, and any one of them makes
the device-suspend stage fail for the whole system:

  1. cnss_pci_suspend_driver()      - the host driver's ->suspend() failed and the
                                      error is turned into -EAGAIN unconditionally
  2. drv_connected == 0             - firmware never registered DRV (WoW) offload;
                                      logged with cnss_pr_dbg, invisible at loglevel=6,
                                      which is why dmesg shows nothing at all
  3. cnss_pci_suspend_bus()         - MHI / PCI link suspend failed

This adds a module parameter `allow_non_drv_suspend` (default on) that lets cases
1 and 2 continue into the PCI link / MHI suspend path instead of aborting the
device suspend. Set it to 0 to get the old behaviour back:

    echo 0 > /sys/module/cnss2/parameters/allow_non_drv_suspend

Cost: without DRV offload the Wi-Fi cannot receive while the system is asleep,
so background push notifications may not arrive until the next wake. That trade
is the point of the switch.

The edit is textual and idempotent, so it applies to both trees the build uses
(src/mods8750 for the OnePlus 13, src/mods8850 for the OnePlus 15 fallback).
"""

import os
import sys

PARAM = """/* allow system suspend to continue when the host driver refuses DRV suspend
 * or firmware reports no DRV (WoW) offload: without this, cnss_pci_suspend()
 * returns -EAGAIN and the whole device-suspend stage fails. Runtime switch:
 *   echo 0 > /sys/module/cnss2/parameters/allow_non_drv_suspend
 */
static bool cnss_pci_allow_non_drv_suspend = true;
module_param_named(allow_non_drv_suspend, cnss_pci_allow_non_drv_suspend,
\t\t   bool, 0644);
MODULE_PARM_DESC(allow_non_drv_suspend,
\t\t "continue suspend when firmware reports no DRV (WoW) support");

"""

SUSPEND_DRIVER_OLD = """\t\t\t#endif  /* OPLUS_FEATURE_WIFI_DCS_SWITCH */
\t\t\tret = -EAGAIN;
\t\t}
"""

SUSPEND_DRIVER_NEW = """\t\t\t#endif  /* OPLUS_FEATURE_WIFI_DCS_SWITCH */
\t\t\tif (cnss_pci_allow_non_drv_suspend) {
\t\t\t\t/* The host driver refused DRV suspend: keep going
\t\t\t\t * into the PCI link / MHI suspend path rather
\t\t\t\t * than failing the whole device suspend.
\t\t\t\t */
\t\t\t\tcnss_pr_info("host driver suspend refused (%d), continuing without DRV\\n",
\t\t\t\t\t     ret);
\t\t\t\tret = 0;
\t\t\t} else {
\t\t\t\tret = -EAGAIN;
\t\t\t}
\t\t}
"""

DRV_CONNECTED_OLD = """\t\tif (!pci_priv->drv_connected_last) {
\t\t\tcnss_pr_dbg("Firmware does not support non-DRV suspend, reject\\n");
\t\t\tret = -EAGAIN;
\t\t\tgoto out;
\t\t}
"""

DRV_CONNECTED_NEW = """\t\tif (!pci_priv->drv_connected_last) {
\t\t\tcnss_pr_dbg("Firmware does not support non-DRV suspend, reject\\n");
\t\t\tif (cnss_pci_allow_non_drv_suspend) {
\t\t\t\tcnss_pr_info("drv_connected=0, continuing suspend without DRV offload\\n");
\t\t\t} else {
\t\t\t\tret = -EAGAIN;
\t\t\t\tgoto out;
\t\t\t}
\t\t}
"""


def fix_one(path):
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        src = f.read()
    if "cnss_pci_allow_non_drv_suspend" in src:
        return 0
    if "cnss_pci_suspend_driver" not in src:
        return 0
    out = src
    edits = 0

    # 1: the parameter, right before the suspend driver helper it guards
    anchor = "static int cnss_pci_suspend_driver(struct cnss_pci_data *pci_priv)\n{"
    if anchor in out:
        out = out.replace(anchor, PARAM + anchor, 1)
        edits += 1

    # 2: inside cnss_pci_suspend_driver() only
    i = out.find("static int cnss_pci_suspend_driver")
    j = out.find("static int cnss_pci_resume_driver")
    if i >= 0 and j > i:
        body = out[i:j]
        if SUSPEND_DRIVER_OLD in body:
            body = body.replace(SUSPEND_DRIVER_OLD, SUSPEND_DRIVER_NEW, 1)
            out = out[:i] + body + out[j:]
            edits += 1

    # 3: only the system-suspend reject site (`ret = -EAGAIN; goto out;`). The other
    # drv_connected check in the file sits in cnss_pci_runtime_suspend and uses
    # `return -EAGAIN;` -- runtime PM retries that on its own and it never blocks
    # a system suspend, so it is deliberately left alone.
    if DRV_CONNECTED_OLD in out:
        n = out.count(DRV_CONNECTED_OLD)
        out = out.replace(DRV_CONNECTED_OLD, DRV_CONNECTED_NEW)
        edits += n

    if out == src:
        return 0
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(out)
    return edits


def main(argv):
    if len(argv) < 2:
        print("usage: cnss_fix618.py <dir> [<dir> ...]", file=sys.stderr)
        return 2
    total = 0
    seen = 0
    for root_dir in argv[1:]:
        for root, _dirs, files in os.walk(root_dir):
            if os.path.basename(root) != "cnss2" or "pci.c" not in files:
                continue
            seen += 1
            path = os.path.join(root, "pci.c")
            n = fix_one(path)
            if n:
                print(f"cnss_fix618: {path}: {n} edits")
                total += n
    print(f"cnss_fix618: {seen} pci.c files, {total} edits")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))