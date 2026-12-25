#!/usr/bin/env python3
"""
Apply verified upstream twrp-14.1 build, linker, relink, and runtime fixes
needed by pure TWRP 14.1 builds on Redmi Note 14 5G / POCO M7 Pro 5G (beryl).

Usage:
    patch_twrp_14.py <twrp_source_root>

All hunks are idempotent and assert exact anchor uniqueness so upstream drift
fails fast instead of silently corrupting the build tree.
"""

from pathlib import Path
import sys


def replace_once(path: Path, old: str, new: str, marker: str) -> bool:
    txt = path.read_text()
    if marker in txt:
        return False
    cnt = txt.count(old)
    assert cnt == 1, f"{path}: expected 1 match for {marker!r} anchor, found {cnt}"
    path.write_text(txt.replace(old, new, 1))
    return True


def patch_kernel_mk(src: Path) -> None:
    p = src / "vendor/twrp/build/tasks/kernel.mk"
    if not p.is_file():
        return
    marker = '$(DEPMOD) -b $(TARGET_RECOVERY_ROOT_OUT)/vendor 1.1;'
    old = """ifeq ($(NEEDS_KERNEL_COPY),true)
ifneq ($(TW_LOAD_VENDOR_MODULES),)
ifdef TARGET_PREBUILT_KERNEL
\t$(call twrp-depmod)
endif
endif
$(INSTALLED_KERNEL_TARGET): $(KERNEL_BIN)
\t$(transform-prebuilt-to-target)
endif"""
    new = """ifeq ($(NEEDS_KERNEL_COPY),true)
$(INSTALLED_KERNEL_TARGET): $(KERNEL_BIN)
\t$(transform-prebuilt-to-target)
ifneq ($(TW_LOAD_VENDOR_MODULES),)
ifdef TARGET_PREBUILT_KERNEL
\t@if [ -x "$(DEPMOD)" ] && [ -n "$$(find $(TARGET_RECOVERY_ROOT_OUT)/vendor/lib/modules -name '*.ko' 2>/dev/null)" ]; then \\
\t\tmkdir -p $(TARGET_RECOVERY_ROOT_OUT)/vendor/lib/modules/1.1; \\
\t\t$(DEPMOD) -b $(TARGET_RECOVERY_ROOT_OUT)/vendor 1.1; \\
\tfi
endif
endif
endif"""
    changed = replace_once(p, old, new, marker)
    print(f"  kernel.mk: {'patched' if changed else 'already patched'}")


def patch_libtar_and_recovery_mk(src: Path) -> None:
    # 1. bootable/recovery/libtar/Android.mk
    lt = src / "bootable/recovery/libtar/Android.mk"
    txt = lt.read_text()
    for old_ndk, new_ndk in [
        ("android.security.apc-ndk_platform", "android.security.apc-ndk"),
        ("android.system.keystore2-V1-ndk_platform", "android.system.keystore2-V4-ndk"),
        ("android.security.authorization-ndk_platform", "android.security.authorization-ndk"),
        ("android.security.maintenance-ndk_platform", "android.security.maintenance-ndk"),
    ]:
        txt = txt.replace(old_ndk, new_ndk)
    assert "-ndk_platform" not in txt, f"{lt}: remaining -ndk_platform reference"

    if "libasync_safe" not in txt:
        old_stat = "LOCAL_STATIC_LIBRARIES += libvold libscrypt_static\n"
        new_stat = "LOCAL_STATIC_LIBRARIES += libvold libscrypt_static libasync_safe\n"
        assert txt.count(old_stat) == 1, f"{lt}: unexpected static libs anchor"
        txt = txt.replace(old_stat, new_stat, 1)

    if "libboot_control_client" not in txt:
        old_gk = "        android.hardware.gatekeeper@1.0 \\\n"
        new_gk = (
            "        android.hardware.gatekeeper-V1-ndk \\\n"
            "        android.hardware.gatekeeper@1.0 \\\n"
            "        lib_android_keymaster_keymint_utils \\\n"
            "        libboot_control_client \\\n"
            "        libsysutils \\\n"
        )
        assert txt.count(old_gk) == 1, f"{lt}: unexpected gatekeeper anchor"
        txt = txt.replace(old_gk, new_gk, 1)

    lt.write_text(txt)
    print("  bootable/recovery/libtar/Android.mk: OK")

    # 2. bootable/recovery/Android.mk
    br = src / "bootable/recovery/Android.mk"
    txt = br.read_text()
    for old_ndk, new_ndk in [
        ("android.security.apc-ndk_platform", "android.security.apc-ndk"),
        ("android.system.keystore2-V1-ndk_platform", "android.system.keystore2-V4-ndk"),
        ("android.security.authorization-ndk_platform", "android.security.authorization-ndk"),
        ("android.security.maintenance-ndk_platform", "android.security.maintenance-ndk"),
    ]:
        txt = txt.replace(old_ndk, new_ndk)
    assert "-ndk_platform" not in txt, f"{br}: remaining -ndk_platform reference"

    if "android.hardware.gatekeeper-V1-ndk" not in txt:
        old_gk = "        android.hardware.gatekeeper@1.0 \\\n"
        new_gk = (
            "        android.hardware.gatekeeper-V1-ndk \\\n"
            "        android.hardware.gatekeeper@1.0 \\\n"
            "        lib_android_keymaster_keymint_utils \\\n"
        )
        assert txt.count(old_gk) == 1, f"{br}: unexpected gatekeeper anchor"
        txt = txt.replace(old_gk, new_gk, 1)

    if "libasync_safe" not in txt:
        old_km = "    LOCAL_STATIC_LIBRARIES += libkeymint_support\n"
        new_km = (
            "    LOCAL_SHARED_LIBRARIES += libsysutils\n"
            "    LOCAL_STATIC_LIBRARIES += libkeymint_support libasync_safe\n"
        )
        assert txt.count(old_km) == 1, f"{br}: unexpected libkeymint_support anchor"
        txt = txt.replace(old_km, new_km, 1)

    br.write_text(txt)
    print("  bootable/recovery/Android.mk: OK")


def patch_prebuilt_mk(src: Path) -> None:
    pb = src / "bootable/recovery/prebuilt/Android.mk"
    txt = pb.read_text()

    # Android 14 installs hwservicemanager to system_ext/bin, not system/bin
    old_hw = "RECOVERY_BINARY_SOURCE_FILES += $(TARGET_OUT_EXECUTABLES)/hwservicemanager\n"
    new_hw = "RECOVERY_BINARY_SOURCE_FILES += $(TARGET_OUT_SYSTEM_EXT_EXECUTABLES)/hwservicemanager\n"
    if new_hw not in txt:
        assert txt.count(old_hw) == 1, f"{pb}: hwservicemanager anchor missing"
        txt = txt.replace(old_hw, new_hw, 1)

    # Keystore2 AIDL interface in Android 14 is V4
    old_ks = "RECOVERY_LIBRARY_SOURCE_FILES += $(TARGET_OUT_SHARED_LIBRARIES)/android.system.keystore2-V1-ndk.so\n"
    new_ks = "RECOVERY_LIBRARY_SOURCE_FILES += $(TARGET_OUT_SHARED_LIBRARIES)/android.system.keystore2-V4-ndk.so\n"
    if new_ks not in txt:
        assert txt.count(old_ks) == 1, f"{pb}: keystore2-V1-ndk.so anchor missing"
        txt = txt.replace(old_ks, new_ks, 1)

    # Include keymint-V3-ndk.so alongside V1-ndk.so
    old_km = "        RECOVERY_LIBRARY_SOURCE_FILES += $(TARGET_OUT_SHARED_LIBRARIES)/android.hardware.security.keymint-V1-ndk.so\n"
    new_km = (
        old_km
        + "        RECOVERY_LIBRARY_SOURCE_FILES += $(TARGET_OUT_SHARED_LIBRARIES)/android.hardware.security.keymint-V3-ndk.so\n"
    )
    if "android.hardware.security.keymint-V3-ndk.so" not in txt:
        assert txt.count(old_km) == 1, f"{pb}: keymint-V1-ndk.so anchor missing"
        txt = txt.replace(old_km, new_km, 1)

    # Include AIDL GateKeeper + libboot_control_client in ramdisk
    old_gk = "        RECOVERY_LIBRARY_SOURCE_FILES += $(TARGET_OUT_SHARED_LIBRARIES)/android.hardware.gatekeeper@1.0.so\n"
    new_gk = (
        "        RECOVERY_LIBRARY_SOURCE_FILES += $(TARGET_OUT_SHARED_LIBRARIES)/android.hardware.gatekeeper-V1-ndk.so\n"
        + old_gk
        + "        RECOVERY_LIBRARY_SOURCE_FILES += $(TARGET_OUT_SHARED_LIBRARIES)/libboot_control_client.so\n"
    )
    if "android.hardware.gatekeeper-V1-ndk.so" not in txt:
        assert txt.count(old_gk) == 1, f"{pb}: gatekeeper@1.0.so anchor missing"
        txt = txt.replace(old_gk, new_gk, 1)

    pb.write_text(txt)
    print("  bootable/recovery/prebuilt/Android.mk: OK")


def patch_partition_fde_and_fstab(src: Path) -> None:
    # 1. bootable/recovery/partition.cpp (Gerrit 8744: remove removed vold FDE calls)
    pt = src / "bootable/recovery/partition.cpp"
    old1 = """\t\t\tif (Key_Directory.empty()) {
\t\t\t\tset_partition_data(Use_Original_Path ? Original_Path.c_str() : Actual_Block_Device.c_str(), Crypto_Key_Location.c_str());
\t\t\t\tif (cryptfs_check_footer() == 0) {
\t\t\t\t\tIs_Encrypted = true;
\t\t\t\t\tIs_Decrypted = false;
\t\t\t\t\tCan_Be_Mounted = false;
\t\t\t\t\tCurrent_File_System = "emmc";
\t\t\t\t\tSetup_Image();
\t\t\t\t\tDataManager::SetValue(TW_CRYPTO_PWTYPE, cryptfs_get_password_type());
\t\t\t\t\tDataManager::SetValue("tw_crypto_pwtype_0", cryptfs_get_password_type());
\t\t\t\t\tDataManager::SetValue(TW_CRYPTO_PASSWORD, "");
\t\t\t\t\tDataManager::SetValue("tw_crypto_display", "");
\t\t\t\t\tif (datamedia)
\t\t\t\t\t\tSetup_Data_Media();
\t\t\t\t} else {
\t\t\t\t\tgui_err("mount_data_footer=Could not mount /data and unable to find crypto footer.");
\t\t\t\t}
\t\t\t} else {"""
    new1 = """\t\t\tif (Key_Directory.empty()) {
\t\t\t\t// Legacy FDE footer detection removed (vold android-14.1 is FBE-only).
\t\t\t\tgui_err("mount_data_footer=Could not mount /data and unable to find crypto footer.");
\t\t\t} else {"""
    replace_once(pt, old1, new1, "Legacy FDE footer detection removed")

    old2 = """#ifdef TW_INCLUDE_CRYPTO
\tif (!UnMount(true))
\t\treturn false;
\tif (Is_Decrypted && !Decrypted_Block_Device.empty()) {
\t\tif (delete_crypto_blk_dev((char*)("userdata")) != 0) {
\t\t\tLOGERR("Error deleting crypto block device, continuing anyway.\\n");
\t\t}
\t}
#endif"""
    new2 = """#ifdef TW_INCLUDE_CRYPTO
\tif (!UnMount(true))
\t\treturn false;
\t// Legacy FDE crypto block device deletion removed (FBE-only).
#endif"""
    replace_once(pt, old2, new2, "Legacy FDE crypto block device deletion removed")
    print("  bootable/recovery/partition.cpp: OK")

    # 2. bootable/recovery/partitionmanager.cpp (exact /data fstab match + Gerrit 8744 FDE removal)
    pm = src / "bootable/recovery/partitionmanager.cpp"
    old_fstab = """\t\tif (parse_userdata) {
\t\t\tif (strstr(fstab_line, "/metadata") && !strstr(fstab_line, "/data")) {
\t\t\t\tif (meta) {
\t\t\t\t\tPartitions.erase(std::find(Partitions.begin(), Partitions.end(), meta));
\t\t\t\t\tdelete meta;
\t\t\t\t\tmeta = NULL;
\t\t\t\t}
\t\t\t} else if (strstr(fstab_line, "/data")) {"""
    new_fstab = """\t\tif (parse_userdata) {
\t\t\t// Match exact 2nd-field mount point so ROM overlay lines like /product/data-app never clobber /data.
\t\t\tchar mnt[256] = "";
\t\t\tsscanf(fstab_line, "%*s %255s", mnt);
\t\t\tif (strcmp(mnt, "/metadata") == 0) {
\t\t\t\tif (meta) {
\t\t\t\t\tPartitions.erase(std::find(Partitions.begin(), Partitions.end(), meta));
\t\t\t\t\tdelete meta;
\t\t\t\t\tmeta = NULL;
\t\t\t\t}
\t\t\t} else if (strcmp(mnt, "/data") == 0) {"""
    replace_once(pm, old_fstab, new_fstab, "Match exact 2nd-field mount point")

    old_pm1 = """\t\t} else {
\t\t\tLOGINFO("FBE setup failed. Trying FDE...\\n");
\t\t\tSet_Crypto_State();
\t\t\tSet_Crypto_Type("block");
\t\t\tint password_type = cryptfs_get_password_type();
\t\t\tif (password_type == CRYPT_TYPE_DEFAULT) {
\t\t\t\tLOGINFO("Device is encrypted with the default password, attempting to decrypt.\\n");
\t\t\t\tif (Decrypt_Device("default_password") == 0) {
\t\t\t\t\tgui_msg("decrypt_success=Successfully decrypted with default password.");
\t\t\t\t\tDataManager::SetValue(TW_IS_ENCRYPTED, 0);
\t\t\t\t} else {
\t\t\t\t\tgui_err("unable_to_decrypt=Unable to decrypt with default password.");
\t\t\t\t}
\t\t\t} else {
\t\t\t\tDataManager::SetValue("TW_CRYPTO_TYPE", password_type);
\t\t\t\tDataManager::SetValue("tw_crypto_pwtype_0", password_type);
\t\t\t}
\t\t}"""
    new_pm1 = """\t\t} else {
\t\t\tLOGERR("FBE setup failed and legacy FDE is not supported on Android 14+.\\n");
\t\t\tgui_err("unable_to_decrypt=Unable to decrypt with default password.");
\t\t}"""
    replace_once(pm, old_pm1, new_pm1, "legacy FDE is not supported")

    old_pm2 = """int TWPartitionManager::Decrypt_Device(string Password, int user_id) {
#ifdef TW_INCLUDE_CRYPTO
\tchar crypto_blkdev[PROPERTY_VALUE_MAX];"""
    new_pm2 = """int TWPartitionManager::Decrypt_Device(string Password, int user_id) {
#ifdef TW_INCLUDE_CRYPTO"""
    replace_once(pm, old_pm2, new_pm2, "Decrypt_Device(string Password, int user_id) {\n#ifdef TW_INCLUDE_CRYPTO\n\tstd::vector")

    old_pm3 = """\tchar isdecrypteddata[PROPERTY_VALUE_MAX];
\tproperty_get("twrp.decrypt.done", isdecrypteddata, "");
\tif (strcmp(isdecrypteddata, "true") == 0) {
\t\tLOGINFO("Data has no decryption required\\n");
\t\treturn 0;
\t}

\tint pwret = -1;
\tpid_t pid = fork();
\tif (pid < 0) {
\t\tLOGERR("fork failed\\n");
\t\treturn -1;
\t} else if (pid == 0) {
\t\t// Child process
\t\tchar cPassword[255];
\t\tstrcpy(cPassword, Password.c_str());
\t\tint ret = cryptfs_check_passwd(cPassword);
\t\texit(ret);
\t} else {
\t\t// Parent
\t\tint status;
\t\tif (TWFunc::Wait_For_Child_Timeout(pid, &status, "Decrypt", 30))
\t\t\tpwret = -1;
\t\telse
\t\t\tpwret = WEXITSTATUS(status) ? -1 : 0;
\t}

\t// Unmount any partitions that were needed for decrypt
\tfor (iter = Partitions.begin(); iter != Partitions.end(); iter++) {
\t\tif ((*iter)->Mount_To_Decrypt) {
\t\t\t(*iter)->UnMount(false);
\t\t}
\t}
\tproperty_set("twrp.mount_to_decrypt", "0");

\tif (pwret != 0) {
\t\tgui_err("fail_decrypt=Failed to decrypt data.");
\t\treturn -1;
\t}

\tproperty_get("ro.crypto.fs_crypto_blkdev", crypto_blkdev, "error");
\tif (strcmp(crypto_blkdev, "error") == 0) {
\t\tLOGERR("Error retrieving decrypted data block device.\\n");
\t} else {
\t\tPost_Decrypt(crypto_blkdev);
\t}
\treturn 0;"""
    new_pm3 = """\t// Legacy FDE password verification removed (FBE-only).
\tLOGERR("No legacy FDE decryption path is available on this device.\\n");
\tfor (iter = Partitions.begin(); iter != Partitions.end(); iter++) {
\t\tif ((*iter)->Mount_To_Decrypt) {
\t\t\t(*iter)->UnMount(false);
\t\t}
\t}
\tproperty_set("twrp.mount_to_decrypt", "0");
\tgui_err("fail_decrypt=Failed to decrypt data.");
\treturn -1;"""
    replace_once(pm, old_pm3, new_pm3, "No legacy FDE decryption path is available")
    print("  bootable/recovery/partitionmanager.cpp: OK")


def patch_vold_aidl_gatekeeper_and_keystore(src: Path) -> None:
    # 1. system/vold/Android.bp
    bp = src / "system/vold/Android.bp"
    old_bp = """    shared_libs: [
        "android.hardware.confirmationui@1.0",
        "android.hardware.gatekeeper@1.0","""
    new_bp = """    shared_libs: [
        "android.hardware.confirmationui@1.0",
        "lib_android_keymaster_keymint_utils",
        "android.hardware.gatekeeper-V1-ndk",
        "android.hardware.gatekeeper@1.0","""
    replace_once(bp, old_bp, new_bp, '"android.hardware.gatekeeper-V1-ndk"')

    # 2. system/vold/Decrypt.cpp (Gerrit 7920 + isOk check + null-safe addAuthToken)
    dec = src / "system/vold/Decrypt.cpp"
    replace_once(
        dec,
        "#include <android/hardware/confirmationui/1.0/types.h>\n",
        "#include <android/hardware/confirmationui/1.0/types.h>\n"
        "#include <aidl/android/hardware/gatekeeper/IGatekeeper.h>\n",
        "#include <aidl/android/hardware/gatekeeper/IGatekeeper.h>",
    )
    replace_once(
        dec,
        "#include <keymasterV4_1/keymaster_utils.h>\n",
        "#include <keymasterV4_1/keymaster_utils.h>\n#include <KeyMintUtils.h>\n",
        "#include <KeyMintUtils.h>",
    )
    replace_once(
        dec,
        "using ::aidl::android::hardware::security::keymint::HardwareAuthToken;\n"
        "using aidl::android::system::keystore2::IKeystoreService;\n"
        "using android::security::keymaster::OperationResult;\n"
        "using android::hardware::keymaster::V4_1::support::blob2hidlVec;\n"
        "using android::hardware::gatekeeper::V1_0::GatekeeperResponse;\n"
        "using GKResponse = ::android::service::gatekeeper::GateKeeperResponse;",
        "using ::aidl::android::hardware::security::keymint::HardwareAuthToken;\n"
        "using ::aidl::android::hardware::security::keymint::km_utils::authToken2AidlVec;\n"
        "using aidl::android::system::keystore2::IKeystoreService;\n"
        "using android::security::keymaster::OperationResult;\n"
        "using android::hardware::keymaster::V4_1::support::blob2hidlVec;\n"
        "using AidlGatekeeperVerifyResp = aidl::android::hardware::gatekeeper::GatekeeperVerifyResponse;\n"
        "using AidlIGatekeeper = aidl::android::hardware::gatekeeper::IGatekeeper;\n"
        "using android::hardware::gatekeeper::V1_0::GatekeeperResponse;\n"
        "using GKResponse = ::android::service::gatekeeper::GateKeeperResponse;\n"
        "using GKResponseCode = ::android::service::gatekeeper::ResponseCode;",
        "using AidlIGatekeeper =",
    )

    old_gk_block = """\t\tif (Password != "!") {
\t\t\tint ret = -1;
\t\t\tbool request_reenroll = false;
\t\t\tandroid::sp<android::hardware::gatekeeper::V1_0::IGatekeeper> gk_device;
\t\t\tgk_device = ::android::hardware::gatekeeper::V1_0::IGatekeeper::getService();
\t\t\tif (gk_device == nullptr) {
\t\t\t\tprintf("failed to get gatekeeper service\\n");
\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t}
\t\t\tif (pwd.handle_len <= 0) {
\t\t\t\tprintf("no password handle supplied\\n");
\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t}
\t\t\tandroid::hardware::hidl_vec<uint8_t> pwd_handle_hidl;
\t\t\tpwd_handle_hidl.setToExternal(const_cast<uint8_t *>((const uint8_t *)pwd.password_handle), pwd.handle_len);
\t\t\tvoid* gk_pwd_token = PersonalizedHashBinary(PERSONALIZATION_USER_GK_AUTH, (char*)&password_token[0], PASSWORD_TOKEN_SIZE);
\t\t\tif (!gk_pwd_token) {
\t\t\t\tprintf("malloc error getting gatekeeper_key\\n");
\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t}
\t\t\tandroid::hardware::hidl_vec<uint8_t> gk_pwd_token_hidl;
\t\t\tGKResponse gkResponse;
\t\t\tgk_pwd_token_hidl.setToExternal(const_cast<uint8_t *>((const uint8_t *)gk_pwd_token), SHA512_DIGEST_LENGTH);
\t\t\tandroid::hardware::Return<void> hwRet =
\t\t\t\tgk_device->verify(fakeUid(user_id), 0 /* challenge */,
\t\t\t\t\t\t\t\t  pwd_handle_hidl,
\t\t\t\t\t\t\t\t  gk_pwd_token_hidl,
\t\t\t\t\t\t\t\t  [&gkResponse]
\t\t\t\t\t\t\t\t\t// []
\t\t\t\t\t\t\t\t\t(const android::hardware::gatekeeper::V1_0::GatekeeperResponse &rsp) {
\t\t\t\t\t\t\t\t\t\t// ret = static_cast<int>(rsp.code); // propagate errors
\t\t\t\t\t\t\t\t\t\tif (rsp.code >= android::hardware::gatekeeper::V1_0::GatekeeperStatusCode::STATUS_OK) {
\t\t\t\t\t\t\t\t\t\t\tprintf("GateKeeper status ok\\n");
\t\t\t\t\t\t\t\t\t\t\tgkResponse = GKResponse::ok({rsp.data.begin(), rsp.data.end()});
\t\t\t\t\t\t\t\t\t\t\tconst hw_auth_token_t* hwAuthToken =
\t\t\t\t\t\t\t\t\t\t\t\treinterpret_cast<const hw_auth_token_t*>(gkResponse.payload().data());
\t\t\t\t\t\t\t\t\t\t\tHardwareAuthToken authToken;
\t\t\t\t\t\t\t\t\t\t\tauthToken.timestamp.milliSeconds = betoh64(hwAuthToken->timestamp);
\t\t\t\t\t\t\t\t\t\t\tauthToken.challenge = hwAuthToken->challenge;
\t\t\t\t\t\t\t\t\t\t\tauthToken.userId = hwAuthToken->user_id;
\t\t\t\t\t\t\t\t\t\t\tauthToken.authenticatorId = hwAuthToken->authenticator_id;
\t\t\t\t\t\t\t\t\t\t\tauthToken.authenticatorType = static_cast<HardwareAuthenticatorType>(
\t\t\t\t\t\t\t\t\t\t\t\t\tbetoh32(hwAuthToken->authenticator_type));
\t\t\t\t\t\t\t\t\t\t\tauthToken.mac.assign(&hwAuthToken->hmac[0], &hwAuthToken->hmac[32]);
\t\t\t\t\t\t\t\t\t\t\tAIBinder* authzAIBinder = AServiceManager_getService("android.security.authorization");
\t\t\t\t\t\t\t\t\t\t\t::ndk::SpAIBinder binder(authzAIBinder);
\t\t\t\t\t\t\t\t\t\t\tauto service = aidl::android::security::authorization::IKeystoreAuthorization::fromBinder(binder);
\t\t\t\t\t\t\t\t\t\t\tif (service == NULL) {
\t\t\t\t\t\t\t\t\t\t\t\tprintf("error: could not connect to keystore service\\n");
\t\t\t\t\t\t\t\t\t\t\t\tALOGE("error: could not connect to keystore service\\n");
\t\t\t\t\t\t\t\t\t\t\t}
\t\t\t\t\t\t\t\t\t\t\tauto binder_result = service->addAuthToken(authToken);
\t\t\t\t\t\t\t\t\t\t}
\t\t\t\t\t\t\t\t\t\telse {
\t\t\t\t\t\t\t\t\t\t\tif (rsp.code == android::hardware::gatekeeper::V1_0::GatekeeperStatusCode::ERROR_RETRY_TIMEOUT) {
\t\t\t\t\t\t\t\t\t\t\t\tprintf("GateKeeper response timeout\\n");
\t\t\t\t\t\t\t\t\t\t\t\tgkResponse = GKResponse::retry(rsp.timeout);
\t\t\t\t\t\t\t\t\t\t\t} else {
\t\t\t\t\t\t\t\t\t\t\t\tprintf("GateKeeper response error\\n");
\t\t\t\t\t\t\t\t\t\t\t\tgkResponse = GKResponse::error();
\t\t\t\t\t\t\t\t\t\t\t}
\t\t\t\t\t\t\t\t\t\t}
\t\t\t\t\t\t\t\t\t}
\t\t\t\t\t\t\t\t );
\t\t\tfree(gk_pwd_token);
\t\t\tif (!hwRet.isOk()) {
\t\t\t\tprintf("gatekeeper verification failed\\n");
\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t}
\t\t}"""

    new_gk_block = """\t\tif (Password != "!") {
\t\t\tint ret = -1;
\t\t\tbool request_reenroll = false;
\t\t\tstd::shared_ptr<AidlIGatekeeper> aidl_gk_device;
\t\t\tandroid::sp<android::hardware::gatekeeper::V1_0::IGatekeeper> gk_device;
\t\t\tconstexpr const char gatekeeperServiceName[] = "android.hardware.gatekeeper.IGatekeeper/default";
\t\t\tif (AServiceManager_isDeclared(gatekeeperServiceName)) {
\t\t\t\t::ndk::SpAIBinder ks2Binder(AServiceManager_waitForService(gatekeeperServiceName));
\t\t\t\taidl_gk_device = AidlIGatekeeper::fromBinder(ks2Binder);
\t\t\t}
\t\t\tif (!aidl_gk_device) {
\t\t\t\tgk_device = ::android::hardware::gatekeeper::V1_0::IGatekeeper::getService();
\t\t\t}
\t\t\tif (!aidl_gk_device && !gk_device) {
\t\t\t\tprintf("failed to get gatekeeper service\\n");
\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t}
\t\t\tGKResponse gkResponse;
\t\t\tif (aidl_gk_device) {
\t\t\t\tif (pwd.handle_len <= 0) {
\t\t\t\t\tprintf("no password handle supplied\\n");
\t\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t\t}
\t\t\t\tandroid::hardware::hidl_vec<uint8_t> pwd_handle_hidl;
\t\t\t\tpwd_handle_hidl.setToExternal(const_cast<uint8_t *>((const uint8_t *)pwd.password_handle), pwd.handle_len);
\t\t\t\tvoid* gk_pwd_token = PersonalizedHashBinary(PERSONALIZATION_USER_GK_AUTH, (char*)&password_token[0], PASSWORD_TOKEN_SIZE);
\t\t\t\tif (!gk_pwd_token) {
\t\t\t\t\tprintf("malloc error getting gatekeeper_key\\n");
\t\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t\t}
\t\t\t\tandroid::hardware::hidl_vec<uint8_t> gk_pwd_token_hidl;
\t\t\t\tgk_pwd_token_hidl.setToExternal(const_cast<uint8_t *>((const uint8_t *)gk_pwd_token), SHA512_DIGEST_LENGTH);
\t\t\t\tAidlGatekeeperVerifyResp rsp;
\t\t\t\tauto result = aidl_gk_device->verify(fakeUid(user_id), 0 /* challenge */, pwd_handle_hidl, gk_pwd_token_hidl, &rsp);
\t\t\t\tfree(gk_pwd_token);
\t\t\t\tif (!result.isOk()) {
\t\t\t\t\tprintf("GateKeeper verify call failed: %s\\n", result.getDescription().c_str());
\t\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t\t}
\t\t\t\tif (rsp.statusCode >= AidlIGatekeeper::STATUS_OK) {
\t\t\t\t\tprintf("GateKeeper status ok\\n");
\t\t\t\t\tgkResponse = GKResponse::ok(authToken2AidlVec(rsp.hardwareAuthToken));
\t\t\t\t} else if (rsp.statusCode == AidlIGatekeeper::ERROR_RETRY_TIMEOUT) {
\t\t\t\t\tprintf("GateKeeper response timeout\\n");
\t\t\t\t\tgkResponse = GKResponse::retry(rsp.timeoutMs);
\t\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t\t} else {
\t\t\t\t\tgkResponse = GKResponse::error();
\t\t\t\t\tprintf("gatekeeper verification failed\\n");
\t\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t\t}
\t\t\t} else if (gk_device) {
\t\t\t\tif (pwd.handle_len <= 0) {
\t\t\t\t\tprintf("no password handle supplied\\n");
\t\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t\t}
\t\t\t\tandroid::hardware::hidl_vec<uint8_t> pwd_handle_hidl;
\t\t\t\tpwd_handle_hidl.setToExternal(const_cast<uint8_t *>((const uint8_t *)pwd.password_handle), pwd.handle_len);
\t\t\t\tvoid* gk_pwd_token = PersonalizedHashBinary(PERSONALIZATION_USER_GK_AUTH, (char*)&password_token[0], PASSWORD_TOKEN_SIZE);
\t\t\t\tif (!gk_pwd_token) {
\t\t\t\t\tprintf("malloc error getting gatekeeper_key\\n");
\t\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t\t}
\t\t\t\tandroid::hardware::hidl_vec<uint8_t> gk_pwd_token_hidl;
\t\t\t\tgk_pwd_token_hidl.setToExternal(const_cast<uint8_t *>((const uint8_t *)gk_pwd_token), SHA512_DIGEST_LENGTH);
\t\t\t\tandroid::hardware::Return<void> hwRet =
\t\t\t\t\tgk_device->verify(fakeUid(user_id), 0 /* challenge */,
\t\t\t\t\t\t\t\t\t  pwd_handle_hidl,
\t\t\t\t\t\t\t\t\t  gk_pwd_token_hidl,
\t\t\t\t\t\t\t\t\t  [&gkResponse]
\t\t\t\t\t\t\t\t\t\t(const android::hardware::gatekeeper::V1_0::GatekeeperResponse &rsp) {
\t\t\t\t\t\t\t\t\t\t\tif (rsp.code >= android::hardware::gatekeeper::V1_0::GatekeeperStatusCode::STATUS_OK) {
\t\t\t\t\t\t\t\t\t\t\t\tprintf("GateKeeper status ok\\n");
\t\t\t\t\t\t\t\t\t\t\t\tgkResponse = GKResponse::ok({rsp.data.begin(), rsp.data.end()});
\t\t\t\t\t\t\t\t\t\t\t} else {
\t\t\t\t\t\t\t\t\t\t\t\tif (rsp.code == android::hardware::gatekeeper::V1_0::GatekeeperStatusCode::ERROR_RETRY_TIMEOUT) {
\t\t\t\t\t\t\t\t\t\t\t\t\tprintf("GateKeeper response timeout\\n");
\t\t\t\t\t\t\t\t\t\t\t\t\tgkResponse = GKResponse::retry(rsp.timeout);
\t\t\t\t\t\t\t\t\t\t\t\t} else {
\t\t\t\t\t\t\t\t\t\t\t\t\tprintf("GateKeeper response error\\n");
\t\t\t\t\t\t\t\t\t\t\t\t\tgkResponse = GKResponse::error();
\t\t\t\t\t\t\t\t\t\t\t\t}
\t\t\t\t\t\t\t\t\t\t\t}
\t\t\t\t\t\t\t\t\t\t}
\t\t\t\t\t\t\t\t\t);
\t\t\t\tfree(gk_pwd_token);
\t\t\t\tif (!hwRet.isOk()) {
\t\t\t\t\tprintf("gatekeeper verification failed\\n");
\t\t\t\t\treturn Free_Return(retval, weaver_key, &pwd);
\t\t\t\t}
\t\t\t}
\t\t\tif (gkResponse.response_code() == GKResponseCode::OK && !gkResponse.payload().empty()) {
\t\t\t\tconst hw_auth_token_t* hwAuthToken =
\t\t\t\t\treinterpret_cast<const hw_auth_token_t*>(gkResponse.payload().data());
\t\t\t\tHardwareAuthToken authToken;
\t\t\t\tauthToken.timestamp.milliSeconds = betoh64(hwAuthToken->timestamp);
\t\t\t\tauthToken.challenge = hwAuthToken->challenge;
\t\t\t\tauthToken.userId = hwAuthToken->user_id;
\t\t\t\tauthToken.authenticatorId = hwAuthToken->authenticator_id;
\t\t\t\tauthToken.authenticatorType = static_cast<HardwareAuthenticatorType>(
\t\t\t\t\t\tbetoh32(hwAuthToken->authenticator_type));
\t\t\t\tauthToken.mac.assign(&hwAuthToken->hmac[0], &hwAuthToken->hmac[32]);
\t\t\t\tAIBinder* authzAIBinder = AServiceManager_getService("android.security.authorization");
\t\t\t\t::ndk::SpAIBinder binder(authzAIBinder);
\t\t\t\tauto service = aidl::android::security::authorization::IKeystoreAuthorization::fromBinder(binder);
\t\t\t\tif (service == NULL) {
\t\t\t\t\tprintf("error: could not connect to keystore service\\n");
\t\t\t\t\tALOGE("error: could not connect to keystore service\\n");
\t\t\t\t} else {
\t\t\t\t\tauto binder_result = service->addAuthToken(authToken);
\t\t\t\t}
\t\t\t}
\t\t}"""
    replace_once(dec, old_gk_block, new_gk_block, "GateKeeper verify call failed")
    print("  system/vold/Android.bp + Decrypt.cpp (AIDL GateKeeper): OK")

    # 3. system/vold/Keystore.cpp (bounded 60s wait instead of infinite hang if TEE fails)
    ks = src / "system/vold/Keystore.cpp"
    replace_once(
        ks,
        '#include "Keystore.h"\n',
        '#include "Keystore.h"\n\n#include <unistd.h>\n',
        "#include <unistd.h>",
    )
    replace_once(
        ks,
        "    ::ndk::SpAIBinder binder(AServiceManager_waitForService(keystore2_service_name));\n",
        "    // Bounded keystore2 wait (60s) to avoid splash hang if keystore2 service cannot start\n"
        "    ::ndk::SpAIBinder binder;\n"
        "    for (int i = 0; i < 120 && binder.get() == nullptr; i++) {\n"
        "        binder = ::ndk::SpAIBinder(AServiceManager_checkService(keystore2_service_name));\n"
        "        if (binder.get() == nullptr) usleep(500 * 1000);\n"
        "    }\n",
        "Bounded keystore2 wait",
    )
    print("  system/vold/Keystore.cpp: OK")


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(f"Usage: {sys.argv[0]} <twrp_source_root>")
    src = Path(sys.argv[1])
    assert src.is_dir(), f"Not a directory: {src}"

    print("Applying verified twrp-14.1 fixes...")
    patch_kernel_mk(src)
    patch_libtar_and_recovery_mk(src)
    patch_prebuilt_mk(src)
    patch_partition_fde_and_fstab(src)
    patch_vold_aidl_gatekeeper_and_keystore(src)
    print("All twrp-14.1 patches applied successfully.")


if __name__ == "__main__":
    main()
