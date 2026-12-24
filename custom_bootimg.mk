# Copyright (C) 2025-2026 The OrangeFox / TWRP Recovery Project
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Custom boot/vendor_boot rules for Redmi Note 14 5G / POCO M7 Pro 5G (beryl).
# Keeps default boot image behavior (AVB enabled) and builds vendor_boot.img
# from the stock HyperOS 3 Header v4 vendor_boot by swapping only the recovery
# ramdisk entry while preserving the stock platform vendor ramdisk, DTB, and
# ramdisk table.

ifdef BUILDING_BOOT_IMAGE
ifeq (true,$(BOARD_AVB_ENABLE))
$(INSTALLED_BOOTIMAGE_TARGET): $(MKBOOTIMG) $(AVBTOOL) $(INTERNAL_BOOTIMAGE_FILES) $(BOARD_AVB_BOOT_KEY_PATH) $(BOARD_GKI_SIGNING_KEY_PATH)
	$(call pretty,"Target boot image: $@")
	$(call build_boot_board_avb_enabled,$@)

.PHONY: bootimage-nodeps
bootimage-nodeps: $(MKBOOTIMG) $(AVBTOOL) $(BOARD_AVB_BOOT_KEY_PATH) $(BOARD_GKI_SIGNING_KEY_PATH)
	@echo "make $@: ignoring dependencies"
	$(foreach b,$(INSTALLED_BOOTIMAGE_TARGET),$(call build_boot_board_avb_enabled,$(b)))
endif
endif

ifdef BUILDING_VENDOR_BOOT_IMAGE
VENDOR_BOOT_STOCK ?= $(DEVICE_PATH)/prebuilt/vendor_boot.img
VENDOR_BOOT_PATCH_DIR := $(PRODUCT_OUT)/vendor_boot_patch

# Prefer native 64-bit magiskboot in TWRP's external/magisk-prebuilt
MAGISKBOOT ?= $(PWD)/external/magisk-prebuilt/prebuilt/magiskboot_x86_64
ifeq ($(wildcard $(MAGISKBOOT)),)
    MAGISKBOOT := $(PWD)/external/magisk-prebuilt/prebuilt/magiskboot_x86
    ifeq ($(wildcard $(MAGISKBOOT)),)
        MAGISKBOOT := $(PWD)/vendor/recovery/tools/magiskboot
        ifeq ($(wildcard $(MAGISKBOOT)),)
            MAGISKBOOT := magiskboot
        endif
    endif
endif

$(INSTALLED_VENDOR_BOOTIMAGE_TARGET): $(recovery_uncompressed_ramdisk) $(VENDOR_BOOT_STOCK) $(AVBTOOL)
	$(call pretty,"Target vendor_boot image: $@ (patched stock Header v4)")
	@if [ ! -f "$(VENDOR_BOOT_STOCK)" ]; then \
		echo "error: missing stock vendor_boot at $(VENDOR_BOOT_STOCK)"; \
		exit 1; \
	fi
	@MAGISKBOOT_BIN="$$(command -v "$(MAGISKBOOT)" || true)"; \
	if [ -z "$$MAGISKBOOT_BIN" ] || [ ! -x "$$MAGISKBOOT_BIN" ]; then \
		echo "error: magiskboot not found or not executable: $(MAGISKBOOT)"; \
		exit 1; \
	fi; \
	echo "Using magiskboot: $$MAGISKBOOT_BIN"; \
	rm -rf "$(VENDOR_BOOT_PATCH_DIR)"; \
	mkdir -p "$(VENDOR_BOOT_PATCH_DIR)"; \
	cp -f "$(VENDOR_BOOT_STOCK)" "$(VENDOR_BOOT_PATCH_DIR)/stock.img"; \
	(cd "$(VENDOR_BOOT_PATCH_DIR)" && "$$MAGISKBOOT_BIN" unpack -n stock.img); \
	if [ -f "$(VENDOR_BOOT_PATCH_DIR)/bootconfig" ]; then \
		sed -i 's/androidboot.selinux=enforcing/androidboot.selinux=permissive/g' "$(VENDOR_BOOT_PATCH_DIR)/bootconfig"; \
		grep -q "androidboot.selinux=permissive" "$(VENDOR_BOOT_PATCH_DIR)/bootconfig" || echo "androidboot.selinux=permissive" >> "$(VENDOR_BOOT_PATCH_DIR)/bootconfig"; \
	fi; \
	if [ -f "$(VENDOR_BOOT_PATCH_DIR)/vendor_ramdisk/recovery.cpio" ]; then \
		cp -f "$(recovery_uncompressed_ramdisk)" "$(VENDOR_BOOT_PATCH_DIR)/vendor_ramdisk/recovery.cpio"; \
		echo "Replaced vendor_ramdisk/recovery.cpio (raw size: $$(du -h "$(recovery_uncompressed_ramdisk)" | cut -f1))"; \
	elif [ -f "$(VENDOR_BOOT_PATCH_DIR)/vendor_ramdisk_recovery.cpio" ]; then \
		cp -f "$(recovery_uncompressed_ramdisk)" "$(VENDOR_BOOT_PATCH_DIR)/vendor_ramdisk_recovery.cpio"; \
		echo "Replaced vendor_ramdisk_recovery.cpio (raw size: $$(du -h "$(recovery_uncompressed_ramdisk)" | cut -f1))"; \
	else \
		echo "error: could not locate unpacked recovery ramdisk cpio in $(VENDOR_BOOT_PATCH_DIR)"; \
		ls -laR "$(VENDOR_BOOT_PATCH_DIR)"; \
		exit 1; \
	fi; \
	(cd "$(VENDOR_BOOT_PATCH_DIR)" && PATCHVBMETAFLAG=true "$$MAGISKBOOT_BIN" repack stock.img new_vendor_boot.img); \
	cp -f "$(VENDOR_BOOT_PATCH_DIR)/new_vendor_boot.img" "$@"
	$(call assert-max-image-size,$@,$(BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE))
	$(AVBTOOL) erase_footer --image $@ >/dev/null 2>&1 || true
	$(AVBTOOL) add_hash_footer \
		--image $@ \
		$(call get-partition-size-argument,$(BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE)) \
		--partition_name vendor_boot $(INTERNAL_AVB_VENDOR_BOOT_SIGNING_ARGS) \
		$(BOARD_AVB_VENDOR_BOOT_ADD_HASH_FOOTER_ARGS)
endif
