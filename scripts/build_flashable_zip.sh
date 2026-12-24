#!/usr/bin/env bash
#
# Copyright (C) 2026 Team Win Recovery Project (Unofficial)
# SPDX-License-Identifier: Apache-2.0
#
# Packages a flashable TWRP installer zip for vendor_boot Header v4 devices
# (Redmi Note 14 5G / POCO M7 Pro 5G - beryl), supporting flashing from an
# existing custom recovery as well as fastboot / fastbootd helper scripts.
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

ZIP_NAME="TWRP-${TWRP_VERSION}-${DEVICE_NAME}-${BUILD_DATE}.zip"
TMP_DIR="$(mktemp -d -t twrp_zip_XXXXXX)"

cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

echo "Packaging TWRP flashable recovery zip: ${ZIP_NAME}..."

# 1. Main vendor_boot image
cp "$VENDOR_BOOT_IMG" "$TMP_DIR/vendor_boot.img"

# 2. Standalone recovery ramdisk (if available)
if [ -f "$OUTPUT_DIR/ramdisk-recovery.cpio" ]; then
  cp "$OUTPUT_DIR/ramdisk-recovery.cpio" "$TMP_DIR/vendor_ramdisk_recovery.cpio"
elif [ -f "$OUTPUT_DIR/vendor_ramdisk_recovery.cpio" ]; then
  cp "$OUTPUT_DIR/vendor_ramdisk_recovery.cpio" "$TMP_DIR/vendor_ramdisk_recovery.cpio"
fi

# 3. Helper flash scripts for fastboot / fastbootd
cat > "$TMP_DIR/flash-whole-image.sh" << 'EOF'
#!/bin/sh
# TWRP (Unofficial) - vendor_boot flash script (bootloader/fastboot mode)
set -e
echo "Reboot your device into bootloader (fastboot) mode first."
echo "WARNING: This build targets HyperOS 3 (Android 16) firmware only."
echo "This will flash vendor_boot.img to /vendor_boot."
echo "Press CTRL-C to abort or ENTER to continue..."
read -r
fastboot devices
fastboot flash vendor_boot vendor_boot.img
fastboot reboot recovery
echo "Finished!"
EOF
chmod 0755 "$TMP_DIR/flash-whole-image.sh"

cat > "$TMP_DIR/flash-whole-image.bat" << 'EOF'
@echo off
echo Reboot your device into bootloader (fastboot) mode first.
echo WARNING: This build targets HyperOS 3 (Android 16) firmware only.
echo This will flash vendor_boot.img to /vendor_boot.
pause
fastboot devices
fastboot flash vendor_boot vendor_boot.img
fastboot reboot recovery
echo Finished!
EOF

cat > "$TMP_DIR/flash-ramdisk.sh" << 'EOF'
#!/bin/sh
# TWRP (Unofficial) - fastbootd recovery ramdisk flash script
set -e
if [ ! -f vendor_ramdisk_recovery.cpio ]; then
  echo "Error: vendor_ramdisk_recovery.cpio not included in this archive."
  exit 1
fi
echo "Reboot your device into fastbootd mode first (fastboot reboot fastboot)."
echo "This will flash vendor_ramdisk_recovery.cpio to vendor_boot:recovery."
echo "Press CTRL-C to abort or ENTER to continue..."
read -r
fastboot devices
fastboot flash vendor_boot:recovery vendor_ramdisk_recovery.cpio
fastboot reboot recovery
echo "Finished!"
EOF
chmod 0755 "$TMP_DIR/flash-ramdisk.sh"

cat > "$TMP_DIR/flash-ramdisk.bat" << 'EOF'
@echo off
if not exist vendor_ramdisk_recovery.cpio (
  echo Error: vendor_ramdisk_recovery.cpio not included in this archive.
  exit /b 1
)
echo Reboot your device into fastbootd mode first (fastboot reboot fastboot).
echo This will flash vendor_ramdisk_recovery.cpio to vendor_boot:recovery.
pause
fastboot devices
fastboot flash vendor_boot:recovery vendor_ramdisk_recovery.cpio
fastboot reboot recovery
echo Finished!
EOF

cat > "$TMP_DIR/INSTALL.txt" << 'EOF'
TWRP (UNOFFICIAL) Installation Guide - Redmi Note 14 5G / POCO M7 Pro 5G (beryl)
===============================================================================

IMPORTANT: Only flash this build on HyperOS 3 (Android 16) firmware.
Do NOT flash it on HyperOS 1 or HyperOS 2.

Option 1: Flashing from an existing custom recovery
- Boot into TWRP / OrangeFox / PBRP and flash this ZIP directly.

Option 2: Flashing full vendor_boot via fastboot (Bootloader mode)
- Reboot to fastboot: adb reboot bootloader
- (Recommended on stock vbmeta)
  fastboot --disable-verity --disable-verification flash vbmeta vbmeta.img
- Flash image:
  fastboot flash vendor_boot vendor_boot.img
  (or run ./flash-whole-image.sh on Linux/macOS or flash-whole-image.bat on Windows)
- Reboot to recovery: fastboot reboot recovery

Option 3: Flashing recovery ramdisk only via fastbootd
- Reboot to fastbootd: fastboot reboot fastboot
- Run ./flash-ramdisk.sh (Linux/macOS) or flash-ramdisk.bat (Windows)
EOF

# 4. META-INF updater structure
mkdir -p "$TMP_DIR/META-INF/com/google/android"

cat > "$TMP_DIR/META-INF/com/google/android/updater-script" << 'EOF'
# TWRP dummy updater-script
EOF

cat > "$TMP_DIR/META-INF/com/google/android/update-binary" << 'EOF'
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

# Determine slot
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

ui_print "- Installation complete!"
ui_print "- Reboot to Recovery when ready."
ui_print "==============================================="
exit 0
EOF
chmod 0755 "$TMP_DIR/META-INF/com/google/android/update-binary"

mkdir -p "$RELEASE_DIR"
(
  cd "$TMP_DIR"
  zip -r "$RELEASE_DIR/$ZIP_NAME" .
)

echo "Successfully built: $RELEASE_DIR/$ZIP_NAME"
