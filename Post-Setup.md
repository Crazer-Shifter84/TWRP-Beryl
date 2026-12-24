# Making TWRP Permanent on `vendor_boot` Devices (Post-Setup)

On devices where recovery lives inside the **`vendor_boot`** partition (common on Android 12–16 Virtual A/B devices), flashing `vendor_boot` once via Fastboot often acts temporary because of **A/B slots (`_a` and `_b`)** or **stock OS recovery-restoration scripts**.

Follow these steps right after booting into your flashed TWRP session.

---

## Step 1: Flash TWRP to Both Slots (`_a` and `_b`)

### Method A: From Inside TWRP (If Supported by Your Build)
1. Copy your TWRP `vendor_boot.img` (or `twrp.img`) to internal storage or USB OTG.
2. Check if your TWRP build supports `vendor_boot` flashing:
   - **Option 1:** Go to **Advanced** > **Flash Current TWRP** and swipe to confirm.
   - **Option 2:** Go to **Install** > **Install Image**, select your `vendor_boot.img`, choose **`vendor_boot`** (or **`Vendor Boot`**) from the partition list, and swipe to confirm.
   *(Note: If you see a "Flash to both slots" checkbox, tick it before swiping.)*

### Method B: Via Fastboot (Most Reliable for `vendor_boot`)
If TWRP does not list `vendor_boot` under **Install Image** (or **Flash Current TWRP** fails), flash both slots explicitly from Fastboot:
```bash
fastboot flash vendor_boot_a twrp.img
fastboot flash vendor_boot_b twrp.img
```
