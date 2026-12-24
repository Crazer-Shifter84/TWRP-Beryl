TWRP Recovery for Xiaomi Redmi Note 14 5G (beryl)

"TWRP" (https://img.shields.io/badge/Recovery-TWRP-blue?style=for-the-badge)
"Device" (https://img.shields.io/badge/Device-Redmi_Note_14_5G-orange?style=for-the-badge)
"Codename" (https://img.shields.io/badge/Codename-beryl-green?style=for-the-badge)

About

This repository contains the device tree for building Team Win Recovery Project (TWRP) for the Xiaomi Redmi Note 14 5G.

Specification| Details
Device| Redmi Note 14 5G
Codename| beryl
Manufacturer| Xiaomi
SoC| MediaTek Dimensity 7025-Ultra
Architecture| ARM64
Android Base| To be determined
Recovery| TWRP

Features

- Touchscreen support
- ADB support
- MTP support
- Partition management
- Backup and restore
- Flash ZIP packages
- File manager
- Log access

Feature availability depends on the actual device-tree implementation and testing.

Repository Structure

device/xiaomi/beryl/
├── Android.bp
├── Android.mk
├── AndroidProducts.mk
├── BoardConfig.mk
├── device.mk
├── recovery/
├── root/
└── README.md

Build Information

The device tree is intended for building a TWRP recovery image.

Build configuration and dependencies must match the device's partition layout, kernel, Android version and recovery implementation.

Device Compatibility

- Xiaomi Redmi Note 14 5G
- Device codename: beryl

Compatibility with other devices is not guaranteed.

Disclaimer

- This project is provided for development and educational purposes.
- The recovery may contain bugs or unsupported features.
- Do not flash untested builds on your primary device.
- The developer is not responsible for device damage, data loss or other issues.
- Always maintain a verified stock firmware backup.

Credits

- Team Win Recovery Project (TWRP)
- Android Open Source Project (AOSP)
- Device-tree contributors
- Open-source Android development community

License

This project follows the licenses of its respective source components. Refer to individual files for licensing information.

---

Maintained for Xiaomi Redmi Note 14 5G (beryl).

⚠️READ Post-Setup.md after flashing vendor_boot.img for post-setup process.
