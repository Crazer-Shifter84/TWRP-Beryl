# TWRP [INITIAL BUILD-READY TO TEST] 14.1 for Xiaomi Redmi Note 14 5G / POCO M7 Pro 5G (`beryl`)

![Recovery](https://img.shields.io/badge/Recovery-TWRP_3.7.1__14-blue?style=for-the-badge)
![Build](https://img.shields.io/badge/Build-INITIAL_BUILD--READY_TO_TEST-orange?style=for-the-badge)
![Device](https://img.shields.io/badge/Device-Redmi_Note_14_5G_(beryl)-green?style=for-the-badge)

> **Compatibility warning:** Prebuilts (`kernel`, `dtb.img`, `vendor_boot.img`, and `vendor_ramdisk/`) are sourced from **HyperOS 3 (Android 16 — `OS3.0.302.0.WOQMIXM`)** via [IQ-HARRY7/device_xiaomi_beryl_recovery](https://github.com/IQ-HARRY7/device_xiaomi_beryl_recovery) (`fox_14.1`). Do **NOT** flash builds from this tree on HyperOS 1 or HyperOS 2.

---

## Device Specifications

| Feature | Specification |
| --- | --- |
| Device | Redmi Note 14 5G / POCO M7 Pro 5G (`beryl` / `citrine`) |
| SoC | MediaTek Dimensity 7025-Ultra (`mt6855`) |
| Architecture | ARM64 (`arm64-v8a` / `armeabi-v7a`) |
| Display | 6.67" AMOLED, 1080 × 2400, 120 Hz |
| Shipped Android | Android 14 (API 34) |
| Target Firmware | HyperOS 3 / Android 16 (`OS3.0.302.0.WOQMIXM`, API 36) |
| Recovery Layout | Header v4 `vendor_boot` (64 MiB), Virtual A/B, Dynamic Partitions |

---

## Upstream Base & Key Decisions

This tree is ported cleanly to **pure TWRP (`twrp-14.1`)** from [`IQ-HARRY7/device_xiaomi_beryl_recovery`](https://github.com/IQ-HARRY7/device_xiaomi_beryl_recovery) branch `fox_14.1` (which merges the working XDA release branch `test` at commit `5ff4a06`).

**Why `fox_14.1` instead of IQ_HARRY_07's other repos?**
- `android_device_xiaomi_beryl_AERA` (`aera-16.0`): experimental AERA port with decryption disabled (`AERA_INCLUDE_CRYPTO := false`) and `custom_bootimg.mk` commented out.
- `device_xiaomi_beryl_recovery` (`PBRP` / `TEST`): debug branches with crypto disabled (`TEST` also contains dumped ramdisk binaries).
- `android_device_xiaomi_beryl_recovery` / `_beryl_2` / `_beryl`: older predecessors lacking later MTP, flashlight, VINTF, and Header v4 repacking fixes.

**Changes made for clean `[UNOFFICIAL]` TWRP 14.1:**
- Removed OrangeFox/PBRP-only files (`fox_beryl.mk`, `pb_beryl.mk`, `vendorsetup.sh`, and OrangeFox/PBRP workflows).
- Removed OrangeFox/PBRP variables and `orangefox_soong.mk` include from [`BoardConfig.mk`](BoardConfig.mk); set clean `TW_DEVICE_VERSION := UNOFFICIAL-beryl` and `TARGET_OTA_ASSERT_DEVICE := beryl,citrine`.
- Fixed `BOARD_DTB_OFFSET` (`0x41ef8000` → `0x47c80000`) to match the actual stock `prebuilt/vendor_boot.img` Header v4 metadata.
- Cleaned duplicate `BOARD_USERDATAIMAGE_FILE_SYSTEM_TYPE` (kept `f2fs`) and duplicate `TARGET_RECOVERY_PIXEL_FORMAT` (kept `RGBX_8888`, fixing blue/red channel swap).
- Set `DEVICE_PATH := $(LOCAL_PATH)` in [`device.mk`](device.mk) (backported from IQ_HARRY_07's AERA fix) so `PRODUCT_SOONG_NAMESPACES` resolves reliably.
- Updated [`custom_bootimg.mk`](custom_bootimg.mk) to prefer native 64-bit `external/magisk-prebuilt/prebuilt/magiskboot_x86_64`, compress the recovery ramdisk explicitly as `lz4_legacy` (matching stock Header v4 format), validate the unpacked recovery ramdisk entry loudly, keep the `bootconfig` SELinux permissive patch, and re-sign with `avbtool` under the 64 MiB limit.
- Fixed `/sspm_2` display label typo (`sspm_1` → `sspm_2`) in [`recovery/root/system/etc/twrp.flags`](recovery/root/system/etc/twrp.flags).
- Removed duplicate `/data` line in [`recovery/root/system/etc/recovery.fstab`](recovery/root/system/etc/recovery.fstab).
- Removed duplicate `vendor.keymint-mitee` init rc lacking `seclabel` under `recovery/root/system/etc/init/` (keeping the properly labeled `vendor/etc/init/` definition imported by `init.recovery.mt6855.rc`).
- Bundled HyperOS 3 API 36 runtime prebuilts (`recovery/root/system/lib64/libc++_v36.so` and `prebuilt/keystore2_v36`, injected via `BOARD_RECOVERY_IMAGE_PREPARE`) — matching upstream OrangeFox's `FOX_ADD_API_V36_PREBUILTS=2` so stock HALs and `keystore2` v4 decryption run on pure TWRP 14.1.
- Added missing transitive vendor library dependencies (`android.hardware.keymaster@3.0`, `@4.0`, `android.hardware.security.rkp-V3-ndk`, `libcppcose_rkp`), removed bogus `android.hardware.keymaster-V4-ndk.so` and duplicate `snapuserd` copy in [`device.mk`](device.mk).
- Removed blocking 2-second debug log dump from [`recovery/root/init.recovery.mt6855.rc`](recovery/root/init.recovery.mt6855.rc), relocated `vendor/etc/vintf/ueventd.rc` → [`recovery/root/vendor/etc/ueventd.rc`](recovery/root/vendor/etc/ueventd.rc) so `system/etc/ueventd.rc`'s `import /vendor/etc/ueventd.rc` actually loads MTK device permissions, removed dead `duchamp` leftover `load_spl.sh`, and hardened [`recovery/root/system/bin/prepdecrypt.sh`](recovery/root/system/bin/prepdecrypt.sh) (append-or-update prop writes, empty-value guards) and [`recovery/root/vendor/bin/init.insmod.sh`](recovery/root/vendor/bin/init.insmod.sh) (POSIX `=`).
- Switched the recovery target to 64-bit-only (`core_64_bit_only.mk`, removing unused 32-bit `TARGET_2ND_ARCH` targets) and added AIDL GateKeeper, KeyMint V3, Boot Control, Fastboot V1, KeyMintUtils, sysutils, and `system_ext/bin/hwservicemanager` relink entries.
- Added dual-ZIP packager ([`scripts/build_flashable_zip.sh`](scripts/build_flashable_zip.sh)) extracting the real `lz4_legacy`-compressed recovery fragment from `vendor_boot.img` with safe `update-binary` checks, [`scripts/patch_twrp_14.py`](scripts/patch_twrp_14.py), [`scripts/patch_vold_fscrypt.py`](scripts/patch_vold_fscrypt.py), and GitHub Actions workflow ([`.github/workflows/TWRP-Build.yml`](.github/workflows/TWRP-Build.yml)) auto-patching upstream `twrp-14.1` build, linker, FDE removal, AIDL GateKeeper, and bounded `keystore2` wait issues.

---

## Status

Upstream `fox_14.1` (HyperOS 3) reports working touchscreen, display, USB/ADB/MTP, FastbootD, internal storage, microSD, FBE decryption, backup/restore, ZIP flashing, partition mounting, reboot options, and vibration, with SELinux running **Permissive**.

This pure TWRP 14.1 port keeps the exact working ramdisk, TEE/KeyMint/Gatekeeper/bootctrl blobs, API 36 `libc++_v36.so` / `keystore2_v36`, sepolicy, and `vendor_boot` repacking strategy, and should be hardware-tested before daily use.

> **Optional UI tuning:** On the 1080×2400 AMOLED panel, if the status bar overlaps the camera cutout, you can adjust `TW_Y_OFFSET` / `TW_H_OFFSET` in `BoardConfig.mk` after first-boot verification.

---

## Building

### Option 1: GitHub Actions (Recommended)
1. Push this branch to GitHub.
2. Open the **Actions** tab → **TWRP [INITIAL BUILD-READY TO TEST] 14.1** → **Run workflow**.
3. Defaults (`twrp-14.1`, `ap2a`, `eng`, `20` GB disk swap + 2 GB zram, `-j3`) produce **1 IMG + 2 ZIPs**:
   - `TWRP-3.7.1_14-UNOFFICIAL-beryl-YYYYMMDD.img` (`vendor_boot.img`)
   - `TWRP-3.7.1_14-UNOFFICIAL-beryl-YYYYMMDD.zip` (recovery-flashable installer; flashes both A/B slots)
   - `TWRP-3.7.1_14-UNOFFICIAL-beryl-fastboot-YYYYMMDD.zip` (PC fastboot & fastbootd toolkit with active-slot, both-slots, and ramdisk-only scripts + `lz4_legacy`-compressed `vendor_ramdisk_recovery.cpio`)
   - SHA-256 checksums and strict Header v4 / `lz4_legacy` / DTB / AVB / API v36 / full ELF `DT_NEEDED` closure verification in the job summary.

### Option 2: Local Build
```bash
repo init --depth=1 --no-repo-verify -g default,-mips,-darwin,-notdefault \
  -u https://github.com/minimal-manifest-twrp/platform_manifest_twrp_aosp.git -b twrp-14.1
repo sync -c -j8 --force-sync --no-clone-bundle --no-tags --optimized-fetch --prune

# Restore external/guava if stripped by remove-minimal.xml
sed -i '/guava/d;/gflags/d' .repo/manifests/remove-minimal.xml
repo sync -c --force-sync --no-clone-bundle --no-tags -j8 external/guava external/gflags

git clone -b TWRP-14.1 https://github.com/Crazer-Shifter84/TWRP-Beryl.git device/xiaomi/beryl

# Apply verified twrp-14.1 build, linker, relink, FDE removal, AIDL GateKeeper, and fscrypt union fixes
python3 device/xiaomi/beryl/scripts/patch_twrp_14.py .
python3 device/xiaomi/beryl/scripts/patch_vold_fscrypt.py system/vold
chmod +x external/magisk-prebuilt/prebuilt/magiskboot_x86_64

export ALLOW_MISSING_DEPENDENCIES=true
source build/envsetup.sh
lunch twrp_beryl-ap2a-eng
mka adbd vendorbootimage
rm -f "$OUT/recovery/root/relink_"*-timestamp
mka relink_libraries relink_binaries vendorbootimage
```

Output image: `out/target/product/beryl/vendor_boot.img` (must stay ≤ 64 MiB).

---

⚠️IF YOU CANNOT BUILD USE THE PROVIDED .img or .zip FILE.

## Flashing

> Always keep a verified stock firmware backup (`vendor_boot`, `vbmeta`, `boot`, `init_boot`) before flashing.

### From Fastboot (first-time installation)
```bash
adb reboot bootloader
fastboot flash vendor_boot TWRP-3.7.1_14-UNOFFICIAL-beryl.img
fastboot reboot recovery
```

Then follow the instructions written in [Post-Setup.md](Post-Setup.md).

---

### From an Existing Custom Recovery
Flash `TWRP-3.7.1_14-UNOFFICIAL-beryl.zip` directly (flashes `vendor_boot` on both slots).

---

## Disclaimer

This project is provided for development and educational purposes without warranty. Always maintain verified stock backups before flashing untested builds.

---

## Credits

- **Team Win Recovery Project (TWRP)** — recovery source & minimal manifest
- **IQ_HARRY_07 (`IQ-HARRY7`)** — primary `fox_14.1` & `aera-16.0` beryl recovery device trees
- **aditya-dumps** — upstream `device_xiaomi_beryl_recovery`
- **Khargosxh18, DarthJabba9, Azzychy, Specko, Eyad, !Cloud, KoaaN, Sharp shooter, egaschnsk, Aditya Prasad, Sairaj**, and all beryl testers
