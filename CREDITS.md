# Credits

This port stands on other people's work. The test number says from which build on something is in.

## Contributors

### [walunt236](https://github.com/walunt236/op13_kernel_6.18)

**Performance tuning** ([`perf/`](perf), [`tools/perf_tune.py`](tools/perf_tune.py))
- Its configuration, source changes, AutoFDO profile and NEON LZ4
- The backports of later kernels' fast paths, SLUB sheaves (later for every kmalloc cache), BBML2 on Oryon, memcomp on 6.18 (on by default from test-103), DAMON off, and the modules left out
- The page-fault retry and `madvise` under the per-VMA lock; page references without an RCU section (test-102)
- Hash tables' addresses and masks as constants in the code (inodes, mounts, futexes, POSIX timers, IP IDs), a per-CPU cache of 64 KB pages with compaction aiming at them, and no folio allocated for the faults ART's garbage collector handles itself (test-103)
- Hot text on a 64 KB boundary, later a 2 MB one; the bootloader's `nohugevmalloc` and `stack_depot_disable=off` ignored
- kCFI, KASAN, KFENCE, the software shadow call stack, the usercopy checks, and SLUB's freelist hardening and debug code off
- binder's debug messages off the transaction path

**Fixes**
- The messages to the CPU's power and memory controller (CPUCP), which 6.18 refused (test-102)
- 6.18.71's nvmem check that would have refused every access to the PMICs' memory; the GMU request that faulted the GPU at every boot; the CoreSight funnel's clock warnings at every wakeup (test-103)
- The reboot panic (the Wi-Fi callback's kCFI type)
- IPA's GSI channel-start timeout returned as an error instead of a panic
- The slab allocator's bookkeeping no longer charged to apps (test-100)
- The OnePlus 13's own `rmnet_shs`, `mm_osvelte`, `shutdown_detect` and `io_metrics` building again
- `/proc/charger/plc` and the display's vblank warnings; OnePlus drivers' log floods rate-limited ([`scripts/vendor_fix.py`](scripts/vendor_fix.py)); binder's `-EAGAIN` no longer logged as an error
- `k618_load` and `k618_probe`: a stack over-read, a leak, unload and log races

**Everything else**
- The netfilter extras (TTL/hop-limit rewriting, IPv6 NAT, ipset, addrtype)
- The flashable image's AVB properties (the stock `boot`'s OS version and patch level)
- The check for OnePlus 15 fallbacks, the check that the drivers' fixes landed, and the fixed build locale

### [JlANBA](https://github.com/JlANBA/op13_kernel_6.18) (Shaosu)

**HMBird II** ([op13_hmbird_II_6.18](https://github.com/JlANBA/op13_hmbird_II_6.18))
- Its kernel side on 6.18: OnePlus' `oplus_bsp_sched_ext` from the OnePlus 15 and, from test-100 on, the OnePlus 16, with its two kernel patches (BPF verifier, CFS guards) and its WALT and `sched_assist` fixes

**Fixes**
- What kept the SoC out of deep sleep: the analysis, and the three rails that must keep their vote (test-101)
- The CoreSight clock fix (test-101; STM from test-102)
- The ColorOS 17.0.2.300 boot fix: the modem's disabled memory region (test-96)
- The Wi-Fi hotspot channel-switch panic (test-96)
- The `mm_osvelte` panic: Rust ashmem (test-91)
- memcomp for daily use: which of its patches, and its defaults by the phone's RAM (test-103)
- More than 15 mobile-data interfaces, and ColorOS 17's async binder call (test-102)
- The haptics, `smcinvoke` (test-98) and battery gauge (test-102) log messages; `waker_identify`'s allocation (test-102)

**Installing and boot**
- The AnyKernel3 zip that installs the kernel into the phone's own `boot` (test-93, after their `scripts/build_ak3.sh`)
- The flashable `boot-full.img`: the zstd-compressed driver layer, and GKI's own kernel command line kept
- The boot options built into the kernel as well as the image's header
- fgetpriority built in (test-91), and the official KernelSU module build used from test-78 to test-88

### [Goldzxcbug](https://github.com/Goldzxcbug/pad2p_kernel_6.18)

The OnePlus Pad 2 Pro port of this kernel. From it, all in test-102:
- ColorOS' mobile-data sharing driver (`oplus_vnet`) working on 6.18, with its IPv6 side
- Firmware loading on ROMs whose SELinux policy was written for 6.6
- A NULL pointer in `midas`, and the UFCS charger thread's idle wait

## Projects this port is built from

- **[JiaqiLi404/android_kernel_618_for_sm8550](https://github.com/JiaqiLi404/android_kernel_618_for_sm8550)** — the Xiaomi 13 Pro (SM8550) 6.18 port this project is based on: its SoC adaptation, driver build approach, kernel changes and boot-image method.
- **[OnePlusOSS](https://github.com/OnePlusOSS)** — [android_kernel_oneplus_sm8850](https://github.com/OnePlusOSS/android_kernel_oneplus_sm8850), [android_kernel_modules_and_devicetree_oneplus_sm8850](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8850), [android_kernel_modules_and_devicetree_oneplus_sm8750](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750), and [android_kernel_modules_and_devicetree_oneplus_sm8975](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8975) for single functions.
- **[palazik/android_kernel_common_oneplus_sm8750](https://github.com/palazik/android_kernel_common_oneplus_sm8750)** — the OnePlus 13 6.6 kernel this port starts from.
- **[LineageOS/android_kernel_oneplus_sm8650-modules](https://github.com/LineageOS/android_kernel_oneplus_sm8650-modules)** — OnePlus' display extension for the OnePlus 12, used as a reference for the brightness interface.
- **Google** — [Android Common Kernel](https://android.googlesource.com/kernel/common), [clang](https://android.googlesource.com/platform/prebuilts/clang/host/linux-x86) and [mkbootimg](https://android.googlesource.com/platform/system/tools/mkbootimg).
- **Qualcomm** — the SoC and techpack drivers.

## Built in or used by the build

- **[tiann/KernelSU](https://github.com/tiann/KernelSU)** — KernelSU, built into the kernel (a module for `init_boot` from test-78 to test-88).
- **[Baka-SU/BakaSU](https://github.com/Baka-SU/BakaSU)** — the KernelSU built into the kernel up to test-76.
- **[maxsteeel/nomount](https://github.com/maxsteeel/nomount)** — NoMount.
- **[aerath-stuff/fgetpriority](https://github.com/aerath-stuff/fgetpriority)** — fgetpriority.
- **[firelzrd/adios](https://github.com/firelzrd/adios)** (Masahito Suzuki) — the ADIOS I/O scheduler.
- **[nakixii/linux](https://github.com/nakixii/linux)** — memcomp, reclaimed memory kept compressed in RAM without a swap device.
- **[google/bbr](https://github.com/google/bbr)** — BBRv3.
- **[osm0sis/AnyKernel3](https://github.com/osm0sis/AnyKernel3)** — the flashable zip's installer, with its arm64 tools ([Magisk](https://github.com/topjohnwu/Magisk)'s `magiskboot` and others).
