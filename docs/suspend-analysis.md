# 待机 suspend 失败分析（本机实测，2026-12-13）

对照上游 `kernel/time/alarmtimer.c`（ACK android17-6.18-lts / torvalds master）与本机 dmesg。

## 现场数据

```
success 245 / fail 167（40.5%）
  failed_freeze        58
  failed_suspend       97
  failed_suspend_late   4
  failed_suspend_noirq  1
last_failed_dev = alarmtimer.1.auto   last_failed_errno = -16
```

```
Freezing user space processes aborted after 0.011 seconds (386 tasks refusing to freeze, wq_busy=0)
Abort: Pending Wakeup Sources: IPA_CLIENT_APPS_WAN_LOW_LAT_CONS rmnet_ctl IPA_CLIENT_APPS_LAN_CONS

cnss_pci 0000:01:00.0: PM: dpm_run_callback(): cnss_pci_suspend [cnss2] returns -11
cnss_pci 0000:01:00.0: PM: failed to suspend: error -11
alarmtimer alarmtimer.1.auto: PM: dpm_run_callback(): platform_pm_suspend returns -16
clk_core_disable/unprepare WARN @ drivers/clk/clk.c:1191 × 1960
```

`alarmtimer.1.auto` 的 wakeup_source 统计：`max_time = 2031 ms`。

## 因果链（按影响排序）

### 1. cnss2 WLAN PCIe suspend 返回 -11（EAGAIN）—— 主因
`cnss_pci_suspend()` 等 WLAN 固件进入 WoW/D3 未获应答。suspend 回调返回 -EAGAIN 会让整个 device suspend 阶段失败，系统立刻 resume。
**可修**：`drivers/net/wireless/cnss2/pci.c`。方向：拿到 EAGAIN 时触发 `cnss_pci_runtime_resume` 后重试一轮，而不是把 EAGAIN 透传给 PM core；或补上 6.18 上缺失的 WoW / packet-filter offload 注册。

### 2. IPA / rmnet wakelock 让 freeze 阶段 0.011 秒就中止 —— 第二主因
**不是**"任务冻不住"，是 pending wakeup source（移动数据 IPA client）让 freezer 主动放弃。关掉移动数据或飞行模式可立即消除这一条。
**可修**：`ipam`/`rmnet` 的 `IPA_CLIENT_APPS_WAN_LOW_LAT_CONS` 需要 suspend 时释放；vendor 侧改动，成本高。优先级低于 1。

### 3. alarmtimer -16 —— **不是 bug，不要改**
上游源码明确：

```c
if (ktime_to_ns(min) < 2 * NSEC_PER_SEC) {
    pm_wakeup_event(dev, 2 * MSEC_PER_SEC);
    return -EBUSY;            /* 设计如此：2 秒内有过期 alarm 就拒绝 suspend */
}
```
`-EBUSY` 是让系统保持唤醒直到该 alarm 触发。改成忽略 -EBUSY 会让 RTC alarm 丢失 → 睡过头、闹钟不响。
真正的问题是**有进程每 2 秒设一次 alarm**（`max_time = 2031 ms` 正好等于这段代码的 2 秒）。本机 timerfd 使用者：`system_server(7)`、`surfaceflinger(5)`、`dsh_app(4)`、`audioserver(2)`、`thermal-engine(2)`、`GMS(1)`。
**方向**：找那个 2 秒周期的 userspace 定时器压下去（thermal-engine / GMS / 某个轮询服务），或调 `alarmtimer` 的 2 秒阈值为可配置 —— 后者属于权衡，不建议默认改。

### 4. clk_core_disable / unprepare 欠配平（1960 次 WARN）
`drivers/clk/clk.c:1191` 是 `clk_core_disable()` 在 `enable_count == 0` 时的 WARN。调用栈模块表指向 `pci_msm_drv`（PCIe，与 cnss2 同一条链路）和 audio dlkm。
**方向**：先定位具体 clk（从 WARN 的调用栈往上翻），补 `clk_prepare_enable` 配平。和 #1 大概率同源 —— PCIe 链路在 suspend 失败后重试时多 disable 了一次。

## 建议修复顺序

1. 先修 #1（cnss2）。它单独就能解释大量 `failed_suspend`，且改动局部。
2. #4 大概率随 #1 一起消失（同一 PCIe 链路），修完 #1 复测再决定。
3. #2 先用飞行模式验证影响面，再决定是否值得动 vendor IPA。
4. #3 不改内核，去查 userspace 的 2 秒定时器。

## 复测方法

```sh
cat /sys/power/suspend_stats/{success,fail,failed_freeze,failed_suspend,last_failed_dev,last_failed_errno}
dmesg | grep -cE "clk_core_disable|refusing to freeze"
```

熄屏 30 分钟，失败率应显著低于当前的 40.5%。
