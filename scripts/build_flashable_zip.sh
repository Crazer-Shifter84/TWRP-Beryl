#!/usr/bin/env bash
#
# Copyright (C) 2026 Team Win Recovery Project (Unofficial)
# SPDX-License-Identifier: Apache-2.0
#
# Generates two ZIP packages for vendor_boot Header v4 devices (beryl):
#   1. Recovery-flashable ZIP: flashes vendor_boot.img to both A/B slots from
#      an existing custom recovery (TWRP / OrangeFox / PBRP).
#   2. Fastboot toolkit ZIP: includes vendor_boot.img, optional standalone
#      recovery ramdisk cpio, and Windows/Linux/macOS fastboot & fastbootd
#      flashing scripts (active slot, both slots, or ramdisk-only).
#

set -euo pipefail

OUTPUT_DIR="${1:-.}"
RELEASE_DIR="${2:-.}"
DEVICE_NAME="${3:-beryl}"
BUILD_DATE="${4:-$(date +%Y%m%d)}"
TWRP_VERSION="${5:-3.7.1_14-UNOFFICIAL}"

VENDOR_BOOT_IMG="$OUTPUT_DIR/vendor_boot.img"
if [ ! -f "$VENDOR_BOOT_IMG" ]; then
  echo "Error: vendor_boot.img not found at $VENDOR_BOOT_IMG"
  exit 1
fi

RECOVERY_ZIP_NAME="TWRP-${TWRP_VERSION}-${DEVICE_NAME}-${BUILD_DATE}.zip"
FASTBOOT_ZIP_NAME="TWRP-${TWRP_VERSION}-${DEVICE_NAME}-fastboot-${BUILD_DATE}.zip"

TMP_REC="$(mktemp -d -t twrp_rec_zip_XXXXXX)"
TMP_FB="$(mktemp -d -t twrp_fb_zip_XXXXXX)"

cleanup() {
  rm -rf "$TMP_REC" "$TMP_FB"
}
trap cleanup EXIT

mkdir -p "$RELEASE_DIR"

# ==============================================================================
# ZIP 1: Recovery-flashable installer ZIP (for flashing from custom recovery)
# ==============================================================================
echo "Packaging recovery-flashable ZIP: ${RECOVERY_ZIP_NAME}..."
cp "$VENDOR_BOOT_IMG" "$TMP_REC/vendor_boot.img"
mkdir -p "$TMP_REC/META-INF/com/google/android"

cat > "$TMP_REC/META-INF/com/google/android/updater-script" << 'EOF'
# TWRP dummy updater-script
EOF

cat > "$TMP_REC/META-INF/com/google/android/update-binary" << 'EOF'
#!/sbin/sh
# TWRP (Unofficial) - vendor_boot recovery installer for beryl
OUTFD=/proc/self/fd/$2
ZIPFILE="$3"

ui_print() {
  echo -e "ui_print $1\nui_print" > "$OUTFD"
}

ui_print "==============================================="
ui_print "      TWRP [INITIAL BUILD-READY TO TEST] 14.1  "
ui_print "       [UNOFFICIAL] vendor_boot Installer      "
ui_print "==============================================="

# Determine active A/B slot
SLOT="$(getprop ro.boot.slot_suffix)"
if [ -z "$SLOT" ]; then
  BOOT_SLOT="$(getprop ro.boot.slot)"
  if [ -n "$BOOT_SLOT" ]; then
    SLOT="_$BOOT_SLOT"
  fi
fi

ui_print "- Active boot slot: ${SLOT:-none}"

# Locate vendor_boot block device
BLOCK_DEV=""
for p in \
  "/dev/block/bootdevice/by-name/vendor_boot${SLOT}" \
  "/dev/block/by-name/vendor_boot${SLOT}" \
  "/dev/block/platform/*/by-name/vendor_boot${SLOT}" \
  "/dev/block/mapper/vendor_boot${SLOT}" \
  "/dev/block/bootdevice/by-name/vendor_boot" \
  "/dev/block/by-name/vendor_boot"
do
  if [ -b "$p" ] || [ -e "$p" ]; then
    BLOCK_DEV="$p"
    break
  fi
done

if [ -z "$BLOCK_DEV" ]; then
  ui_print "! Error: Unable to find vendor_boot partition block device."
  exit 1
fi

ui_print "- Target partition: $BLOCK_DEV"
ui_print "- Extracting vendor_boot.img..."

TMP_EXTRACT="/dev/tmp/twrp_install_$$"
mkdir -p "$TMP_EXTRACT"
unzip -o "$ZIPFILE" "vendor_boot.img" -d "$TMP_EXTRACT" >/dev/null 2>&1 || {
  ui_print "! Failed to extract vendor_boot.img from zip!"
  rm -rf "$TMP_EXTRACT"
  exit 1
}

ui_print "- Flashing TWRP image to vendor_boot${SLOT}..."
dd if="$TMP_EXTRACT/vendor_boot.img" of="$BLOCK_DEV" bs=4096 2>/dev/null
sync

# Also flash inactive slot if A/B slot suffix exists
if [ -n "$SLOT" ]; then
  OTHER_SLOT="_b"
  [ "$SLOT" = "_b" ] && OTHER_SLOT="_a"
  for other_p in \
    "/dev/block/bootdevice/by-name/vendor_boot${OTHER_SLOT}" \
    "/dev/block/by-name/vendor_boot${OTHER_SLOT}" \
    "/dev/block/platform/*/by-name/vendor_boot${OTHER_SLOT}"
  do
    if [ -b "$other_p" ] || [ -e "$other_p" ]; then
      ui_print "- Also flashing inactive slot (${OTHER_SLOT}): $other_p..."
      dd if="$TMP_EXTRACT/vendor_boot.img" of="$other_p" bs=4096 2>/dev/null
      sync
      break
    fi
  done
fi

rm -rf "$TMP_EXTRACT"

ui_print "- Installation complete (both slots updated)!"
ui_print "- Reboot to Recovery when ready."
ui_print "==============================================="
exit 0
EOF
chmod 0755 "$TMP_REC/META-INF/com/google/android/update-binary"

(cd "$TMP_REC" && zip -r "$RELEASE_DIR/$RECOVERY_ZIP_NAME" .)

# ==============================================================================
# ZIP 2: Fastboot & FastbootD toolkit ZIP (for flashing from a PC)
# ==============================================================================
echo "Packaging fastboot toolkit ZIP: ${FASTBOOT_ZIP_NAME}..."
cp "$VENDOR_BOOT_IMG" "$TMP_FB/vendor_boot.img"

if [ -f "$OUTPUT_DIR/ramdisk-recovery.cpio" ]; then
  cp "$OUTPUT_DIR/ramdisk-recovery.cpio" "$TMP_FB/vendor_ramdisk_recovery.cpio"
elif [ -f "$OUTPUT_DIR/vendor_ramdisk_recovery.cpio" ]; then
  cp "$OUTPUT_DIR/vendor_ramdisk_recovery.cpio" "$TMP_FB/vendor_ramdisk_recovery.cpio"
fi

cat > "$TMP_FB/flash-whole-image.sh" << 'EOF'
#!/bin/sh
set -e
echo "WARNING: HyperOS 3 (Android 16) firmware ONLY. Do NOT flash on HyperOS 1/2."
echo "Reboot your device to bootloader (fastboot) mode first."
echo "This flashes vendor_boot.img to the active vendor_boot slot."
echo "Press CTRL-C to abort or ENTER to continue..."
read -r
fastboot devices
fastboot flash vendor_boot vendor_boot.img
fastboot reboot recovery
echo "Finished!"
EOF
chmod 0755 "$TMP_FB/flash-whole-image.sh"

cat > "$TMP_FB/flash-whole-image.bat" << 'EOF'
@echo off
echo WARNING: HyperOS 3 (Android 16) firmware ONLY. Do NOT flash on HyperOS 1/2.
echo Reboot your device to bootloader (fastboot) mode first.
echo This flashes vendor_boot.img to the active vendor_boot slot.
pause
fastboot devices
fastboot flash vendor_boot vendor_boot.img
fastboot reboot recovery
echo Finished!
EOF

cat > "$TMP_FB/flash-both-slots.sh" << 'EOF'
#!/bin/sh
set -e
echo "WARNING: HyperOS 3 (Android 16) firmware ONLY. Do NOT flash on HyperOS 1/2."
echo "Reboot your device to bootloader (fastboot) mode first."
echo "This flashes vendor_boot.img to BOTH vendor_boot_a and vendor_boot_b."
echo "Press CTRL-C to abort or ENTER to continue..."
read -r
fastboot devices
fastboot flash vendor_boot_a vendor_boot.img
fastboot flash vendor_boot_b vendor_boot.img
fastboot reboot recovery
echo "Finished!"
EOF
chmod 0755 "$TMP_FB/flash-both-slots.sh"

cat > "$TMP_FB/flash-both-slots.bat" << 'EOF'
@echo off
echo WARNING: HyperOS 3 (Android 16) firmware ONLY. Do NOT flash on HyperOS 1/2.
echo Reboot your device to bootloader (fastboot) mode first.
echo This flashes vendor_boot.img to BOTH vendor_boot_a and vendor_boot_b.
pause
fastboot devices
fastboot flash vendor_boot_a vendor_boot.img
fastboot flash vendor_boot_b vendor_boot.img
fastboot reboot recovery
echo Finished!
EOF

cat > "$TMP_FB/flash-ramdisk.sh" << 'EOF'
#!/bin/sh
set -e
if [ ! -f vendor_ramdisk_recovery.cpio ]; then
  echo "Error: vendor_ramdisk_recovery.cpio not included in this archive."
  exit 1
fi
echo "Reboot your device to fastbootd mode first (fastboot reboot fastboot)."
echo "This flashes vendor_ramdisk_recovery.cpio to vendor_boot:recovery."
echo "Press CTRL-C to abort or ENTER to continue..."
read -r
fastboot devices
fastboot flash vendor_boot:recovery vendor_ramdisk_recovery.cpio
fastboot reboot recovery
echo "Finished!"
EOF
chmod 0755 "$TMP_FB/flash-ramdisk.sh"

cat > "$TMP_FB/flash-ramdisk.bat" << 'EOF'
@echo off
if not exist vendor_ramdisk_recovery.cpio (
  echo Error: vendor_ramdisk_recovery.cpio not included in this archive.
  exit /b 1
)
echo Reboot your device to fastbootd mode first (fastboot reboot fastboot).
echo This flashes vendor_ramdisk_recovery.cpio to vendor_boot:recovery.
pause
fastboot devices
fastboot flash vendor_boot:recovery vendor_ramdisk_recovery.cpio
fastboot reboot recovery
echo Finished!
EOF

cat > "$TMP_FB/INSTALL.txt" << 'EOF'
TWRP [INITIAL BUILD-READY TO TEST] 14.1 — Fastboot Toolkit (beryl)
==================================================================

IMPORTANT: Only flash this build on HyperOS 3 (Android 16) firmware.
Do NOT flash it on HyperOS 1 or HyperOS 2.

1. Active slot only (Bootloader / Fastboot mode):
   - adb reboot bootloader
   - Linux/macOS: ./flash-whole-image.sh
   - Windows:     flash-whole-image.bat

2. Both A/B slots (Recommended — see Post-Setup.md):
   - adb reboot bootloader
   - Linux/macOS: ./flash-both-slots.sh
   - Windows:     flash-both-slots.bat

3. Recovery ramdisk only (FastbootD mode):
   - fastboot reboot fastboot
   - Linux/macOS: ./flash-ramdisk.sh
   - Windows:     flash-ramdisk.bat

Note: On stock vbmeta, you may also need:
   fastboot --disable-verity --disable-verification flash vbmeta vbmeta.img
EOF

(cd "$TMP_FB" && zip -r "$RELEASE_DIR/$FASTBOOT_ZIP_NAME" .)

echo "Successfully built:"
echo "  - $RELEASE_DIR/$RECOVERY_ZIP_NAME"
echo "  - $RELEASE_DIR/$FASTBOOT_ZIP_NAME"
