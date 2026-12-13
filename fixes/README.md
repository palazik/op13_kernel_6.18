# fixes/

针对 test-86 待机耗电（suspend 40% 失败）的补丁草案。

## cnss2-suspend-nonDRV.patch

改 `vendor/qcom/opensource/wlan/platform/cnss2/pci.c`（来自 `src/mods8850`，
pin `5ab2a689ff87d7d28c511f1762cf41c1b90d965a`）。

问题：`cnss_pci_suspend()` 在三个位置直接 `return -EAGAIN`，任何一个都会让
整个 device suspend 阶段失败：

1. `cnss_pci_suspend_driver()` — qcacld 的 suspend 回调失败一律转成 `-EAGAIN`
2. `drv_connected == 0` — 固件没登记 WoW 时 `-EAGAIN`（本机最可能命中这里，
   那条日志是 `cnss_pr_dbg`，被 `loglevel=6` 吞掉，所以 dmesg 里看不到）
3. `suspend_bus()` — MHI / PCI link 失败

补丁做法：加一个 module param `allow_non_drv_suspend`（默认 `true`），
让 suspend 在 1、2 两种情况下继续走 PCI link / MHI 的 suspend 路径，
而不是把错误透传给 PM core。运行时可以 `echo 0 > /sys/module/cnss2/parameters/allow_non_drv_suspend` 关掉。

**代价**：走 non-DRV 路径时 Wi-Fi 不靠 WoW 收包，待机时可能收不到后台推送，
唤醒后要等 Wi-Fi 重连/扫描。这是用「能睡着」换「睡眠中不那么灵」，需要实测权衡。

## 应用方式

仓库的 `tools/perf_tune.py` 只把 `perf/patches/` 应用到 `src/common`（ACK），
而 cnss2 在 `src/mods8850`，所以这个补丁不能放 `perf/patches/`。

在 `scripts/fetch.sh` 跑完之后、`build_vendor.sh` 之前手动应用：

```sh
cd "$(dirname "$0")/.."     # 仓库根
patch -p1 -d src/mods8850 < fixes/cnss2-suspend-nonDRV.patch
```

或者接进 CI，在 `scripts/build_vendor.sh` 开头加一行同样的 `patch`。

## 验证

刷入后熄屏 30 分钟，对比：

```sh
cat /sys/power/suspend_stats/{success,fail,failed_suspend}
dmesg | grep -c "cnss_pci.*returns -11"
```

目标：`fail` 显著下降、`cnss_pci` 的 -11 消失。如果 `fail` 还在涨，
`last_failed_dev` 变成谁，就是下一个要修的点（本机当前是 `alarmtimer.1.auto`，
那是上游设计不是 bug，见 docs/suspend-analysis.md）。
