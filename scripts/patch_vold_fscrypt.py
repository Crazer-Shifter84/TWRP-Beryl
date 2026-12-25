#!/usr/bin/env python3
"""
Backport TeamWin/android_system_vold commit b45786cb9e
("vold: dynamically choose fscrypt policy [2/2]") onto twrp-14.1.

TeamWin/android_bootable_recovery (android-14.1) already carries [1/2]
(commit 97b849918c) in libtar/{block,append,extract}.c, while
TeamWin/android_system_vold (android-14.1) lacks [2/2].

Notes for android-14.1 compatibility:
  - Keeps vold_defaults.go and Android.bp untouched (Android.bp still references
    "vold_defaults").
  - Removes the isFsKeyringSupported() branch from fscrypt_policy.cpp because
    android-14.1 removed that helper (always uses FS_IOC_GET_ENCRYPTION_POLICY_EX).
  - Preserves Decrypt.cpp's android-14.1 UserPolicies map type
    (it->second.internal.key_raw_ref[0]) and #include <stdint.h>.
  - Uses fixed-size FSCRYPT_KEY_IDENTIFIER_SIZE_HEX buffers instead of VLAs and
    adds null/size guards to satisfy vold's -Werror and clang-tidy checks.
  - Marks get_policy_content as extern "C" in case DEBUG is ever enabled in libtar.
"""

from pathlib import Path
import sys

FSCRYPT_POLICY_H = """\
/*
 * Copyright (C) 2016 The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#ifndef _FS_CRYPT_H_
#define _FS_CRYPT_H_

#include <sys/cdefs.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <cutils/multiuser.h>
#include <linux/fs.h>

__BEGIN_DECLS

#define FS_KEY_DESCRIPTOR_SIZE_HEX (2 * FS_KEY_DESCRIPTOR_SIZE + 1)
#define FSCRYPT_KEY_IDENTIFIER_SIZE_HEX ((2 * FSCRYPT_KEY_IDENTIFIER_SIZE) + 1)

#define USER_CE_FSCRYPT_POLICY           "CE"
#define USER_DE_FSCRYPT_POLICY           "DE"
#define SYSTEM_DE_FSCRYPT_POLICY         "DK"

#define SYSTEM_DE_KEY                     "DK"
#define USER_CE_KEY                       "C"
#define USER_DE_KEY                       "D"

/* modes not supported by upstream kernel, so not in <linux/fs.h> */
#define FS_ENCRYPTION_MODE_AES_256_HEH      126
#define FS_ENCRYPTION_MODE_PRIVATE          127

/* new definition, not yet in Bionic's <linux/fs.h> */
#ifndef FS_ENCRYPTION_MODE_ADIANTUM
#define FS_ENCRYPTION_MODE_ADIANTUM         9
#endif

/* new definition, not yet in Bionic's <linux/fs.h> */
#ifndef FS_POLICY_FLAG_DIRECT_KEY
#define FS_POLICY_FLAG_DIRECT_KEY           0x4
#endif

#define HEX_LOOKUP "0123456789abcdef"

bool fscrypt_set_mode();

#undef fscrypt_policy
typedef union fscrypt_policy {
\tuint8_t version;
\tstruct fscrypt_policy_v1 v1;
\tstruct fscrypt_policy_v2 v2;
} fscrypt_policy;

bool lookup_ref_key(fscrypt_policy *fep, uint8_t* policy_type);

bool lookup_ref_tar(fscrypt_policy *fep, uint8_t *policy);

bool fscrypt_policy_get_struct(const char *directory, fscrypt_policy *fep);

bool fscrypt_policy_set_struct(const char *directory, fscrypt_policy *fep);

void bytes_to_hex(const uint8_t *bytes, size_t num_bytes, char *hex);

uint8_t* get_policy_descriptor(fscrypt_policy* fep);

void* get_policy(const fscrypt_policy* fep);

uint8_t get_policy_size(fscrypt_policy* fep, bool hex);

int fscrypt_policy_size(const fscrypt_policy *policy);

void get_policy_content(fscrypt_policy* fep, char* content);
__END_DECLS

#endif // _FS_CRYPT_H_
"""

FSCRYPT_POLICY_CPP = """\
/*
 * Copyright (C) 2015 The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#include <array>

#include <asm/ioctl.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/fs.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <unistd.h>

#include <android-base/file.h>
#include <android-base/logging.h>
#include <cutils/properties.h>
#include <logwrap/logwrap.h>
#include <utils/misc.h>
#include <fscrypt/fscrypt.h>
#include "KeyUtil.h"

#include "fscrypt_policy.h"

static int encryption_mode = FS_ENCRYPTION_MODE_PRIVATE;

bool fscrypt_is_native() {
    char value[PROPERTY_VALUE_MAX];
    property_get("ro.crypto.type", value, "none");
    return !strcmp(value, "file");
}

extern "C" void bytes_to_hex(const uint8_t *bytes, size_t num_bytes, char *hex) {
    for (size_t i = 0; i < num_bytes; i++) {
        sprintf(&hex[2 * i], "%02x", bytes[i]);
    }
}

extern "C" bool fscrypt_set_mode() {
    const char* mode_file = "/data/unencrypted/mode";
    struct stat st;
    if (stat(mode_file, &st) != 0 || st.st_size <= 0) {
        printf("Invalid encryption mode file %s\\n", mode_file);
        return false;
    }
    ssize_t mode_size = st.st_size;
    char contents_encryption_mode[mode_size + 1];
    memset((void*)contents_encryption_mode, 0, mode_size + 1);
    int fd = open(mode_file, O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        printf("error opening '%s': %s\\n", mode_file, strerror(errno));
        return false;
    }
    if (read(fd, contents_encryption_mode, mode_size) != mode_size) {
        printf("read error on '%s': %s\\n", mode_file, strerror(errno));
        close(fd);
        return false;
    }
    close(fd);

    std::string contents_encryption_mode_string = std::string(contents_encryption_mode);
    int pos = contents_encryption_mode_string.find(":");
    LOG(INFO) << "contents_encryption_mode_string: " << contents_encryption_mode_string.substr(0, pos);

    if (contents_encryption_mode_string.substr(0, pos) == "software") {
        encryption_mode = FS_ENCRYPTION_MODE_AES_256_XTS;
    } else if (contents_encryption_mode_string.substr(0, pos) == "ice") {
        encryption_mode = FS_ENCRYPTION_MODE_PRIVATE;
    } else {
        printf("Invalid encryption mode '%s'\\n", contents_encryption_mode);
        return false;
    }

    printf("set encryption mode to %i\\n", encryption_mode);
    return true;
}

extern "C" bool fscrypt_policy_set_struct(const char *directory, fscrypt_policy *fep) {
    if (!fep) return false;
    void* policy = get_policy(fep);
    if (!policy) return false;
    int fd = open(directory, O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (fd == -1) {
        printf("failed to open %s\\n", directory);
        PLOG(ERROR) << "Failed to open directory " << directory;
        return false;
    }
    if (ioctl(fd, FS_IOC_SET_ENCRYPTION_POLICY, policy)) {
        PLOG(ERROR) << "Failed to set encryption policy for " << directory;
        close(fd);
        return false;
    }
    close(fd);
    return true;
}

extern "C" bool fscrypt_policy_get_struct(const char *directory, fscrypt_policy *fep) {
    if (!fep) return false;
    int fd = open(directory, O_DIRECTORY | O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (fd == -1) {
        PLOG(ERROR) << "Failed to open directory " << directory;
        return false;
    }
    memset(fep, 0, sizeof(fscrypt_policy));
    struct fscrypt_get_policy_ex_arg ex_policy = {0};

    ex_policy.policy_size = sizeof(ex_policy.policy);
    if (ioctl(fd, FS_IOC_GET_ENCRYPTION_POLICY_EX, &ex_policy) != 0) {
        PLOG(ERROR) << "Failed to get encryption policy for " << directory;
        close(fd);
        return false;
    }
    memcpy(fep, &ex_policy.policy, sizeof(ex_policy.policy));
    close(fd);
    return true;
}

extern "C" uint8_t* get_policy_descriptor(fscrypt_policy* fep) {
    if (!fep) return NULL;
    switch (fep->version) {
        case FSCRYPT_POLICY_V1:
            return fep->v1.master_key_descriptor;
        case FSCRYPT_POLICY_V2:
            return fep->v2.master_key_identifier;
        default:
            return NULL;
    }
}

extern "C" uint8_t get_policy_size(fscrypt_policy* fep, bool hex) {
    if (!fep) return 0;
    switch (fep->version) {
        case FSCRYPT_POLICY_V1:
            return hex ? FS_KEY_DESCRIPTOR_SIZE_HEX : FSCRYPT_KEY_DESCRIPTOR_SIZE;
        case FSCRYPT_POLICY_V2:
            return hex ? FSCRYPT_KEY_IDENTIFIER_SIZE_HEX : FSCRYPT_KEY_IDENTIFIER_SIZE;
    }
    return 0;
}

extern "C" void* get_policy(const fscrypt_policy *fep) {
    if (!fep) return NULL;
    switch (fep->version) {
        case FSCRYPT_POLICY_V1:
            return (void*)&(fep->v1);
        case FSCRYPT_POLICY_V2:
            return (void*)&(fep->v2);
    }
    return NULL;
}

extern "C" int fscrypt_policy_size(const fscrypt_policy *fep) {
    if (!fep) return 0;
    switch (fep->version) {
        case FSCRYPT_POLICY_V1:
            return sizeof(fep->v1);
        case FSCRYPT_POLICY_V2:
            return sizeof(fep->v2);
    }
    return 0;
}

extern "C" void get_policy_content(fscrypt_policy* fep, char* content) {
    if (!fep || !content) return;
    switch (fep->version) {
        case FSCRYPT_POLICY_V1:
            sprintf(content, "%i %i %i %i %s", (int)fep->v1.version,
                (int)fep->v1.contents_encryption_mode,
                (int)fep->v1.filenames_encryption_mode,
                (int)fep->v1.flags,
                fep->v1.master_key_descriptor);
            break;
        case FSCRYPT_POLICY_V2:
            sprintf(content, "%i %i %i %i %s", (int)fep->v2.version,
                (int)fep->v2.contents_encryption_mode,
                (int)fep->v2.filenames_encryption_mode,
                (int)fep->v2.flags,
                fep->v2.master_key_identifier);
            break;
    }
}
"""

FSCRYPT_POLICY_GET_CPP = """\
/*
 * Copyright (C) 2016 Team Win Recovery Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "fscrypt_policy.h"
#include "fscrypt/fscrypt.h"

int main(int argc, char *argv[]) {
    if (argc != 2) {
        printf("Must specify a path\\n");
        return -1;
    } else {
        fscrypt_policy fep;
        if (fscrypt_policy_get_struct(argv[1], &fep)) {
            uint8_t* descriptor = get_policy_descriptor(&fep);
            uint8_t size = get_policy_size(&fep, false);
            if (!descriptor || size == 0 || size > FSCRYPT_KEY_IDENTIFIER_SIZE) {
                printf("No policy set\\n");
                return 0;
            }
            char policy_hex[FSCRYPT_KEY_IDENTIFIER_SIZE_HEX];
            bytes_to_hex(descriptor, size, policy_hex);
            printf("%s\\n", policy_hex);
        } else {
            printf("No policy set\\n");
        }
    }
    return 0;
}
"""

DECRYPT_NEW_BLOCK = """\
static bool lookup_ref_key_internal(std::map<userid_t, UserPolicies> key_map, const uint8_t* policy, uint8_t size, userid_t* user_id) {
\tif (!policy || size == 0 || size > FSCRYPT_KEY_IDENTIFIER_SIZE) return false;
\tchar policy_string_hex[FSCRYPT_KEY_IDENTIFIER_SIZE_HEX];
\tchar key_map_hex[FSCRYPT_KEY_IDENTIFIER_SIZE_HEX];
\tbytes_to_hex(policy, size, policy_string_hex);

    for (std::map<userid_t, UserPolicies>::iterator it=key_map.begin(); it!=key_map.end(); ++it) {
\t\tif (it->second.internal.key_raw_ref.size() < size) continue;
\t\tbytes_to_hex(reinterpret_cast<const uint8_t*>(&it->second.internal.key_raw_ref[0]), size, key_map_hex);
\t\tstd::string key_map_hex_string = std::string(key_map_hex);
\t\tif (key_map_hex_string == policy_string_hex) {
            *user_id = it->first;
            return true;
        }
    }
    return false;
}

extern "C" bool lookup_ref_key(fscrypt_policy* fep, uint8_t* policy_type) {
\tif (!fep || !policy_type) return false;
\tuserid_t user_id = 0;
\tstd::string policy_type_string;

\tuint8_t *descriptor = get_policy_descriptor(fep);
\tuint8_t size = get_policy_size(fep, false);
\tif (!descriptor || size == 0 || size > FSCRYPT_KEY_IDENTIFIER_SIZE) return false;
\tchar policy_hex[FSCRYPT_KEY_IDENTIFIER_SIZE_HEX];
\tbytes_to_hex(descriptor, size, policy_hex);
\tif (de_key_raw_ref.size() >= size && std::strncmp((const char*)descriptor, de_key_raw_ref.c_str(), size) == 0) {
\t\tpolicy_type_string = std::to_string(fep->version) + SYSTEM_DE_FSCRYPT_POLICY;
\t\tmemcpy(policy_type, policy_type_string.data(), policy_type_string.size());
\t\treturn true;
\t}
\tif (!lookup_ref_key_internal(s_de_policies, descriptor, size, &user_id)) {
\t\tif (!lookup_ref_key_internal(s_ce_policies, descriptor, size, &user_id)) return false;
\t\telse policy_type_string = std::to_string(fep->version) + USER_CE_FSCRYPT_POLICY + std::to_string(user_id);
\t} else {
\t\tpolicy_type_string = std::to_string(fep->version) + USER_DE_FSCRYPT_POLICY + std::to_string(user_id);
\t}

\tmemcpy(policy_type, policy_type_string.data(), policy_type_string.size());
\tprintf("storing policy type: %s\\n", policy_type);
\treturn true;
}

extern "C" bool lookup_ref_tar(fscrypt_policy *fep, uint8_t* policy) {
\tif (!fep || !policy) return false;
\tif (fep->version != FSCRYPT_POLICY_V1 && fep->version != FSCRYPT_POLICY_V2) {
\t\tprintf("Unexpected version: %d\\n", (int)fep->version);
\t\treturn false;
\t}
\tuint8_t size = get_policy_size(fep, false);
\tuint8_t *descriptor = get_policy_descriptor(fep);
\tif (!descriptor || size == 0 || size > FSCRYPT_KEY_IDENTIFIER_SIZE) return false;
\tstd::string policy_type_string = std::string((char *) descriptor);
\tchar policy_hex[FSCRYPT_KEY_IDENTIFIER_SIZE_HEX];
\tbytes_to_hex(descriptor, size, policy_hex);
\tif (policy_type_string.size() < 3) {
\t\tprintf("unknown policy type: %s\\n", descriptor);
\t\treturn false;
\t}
\tif (policy_type_string.substr(1, 2) == SYSTEM_DE_KEY) {
\t\tmemcpy(policy, de_key_raw_ref.data(), de_key_raw_ref.size());
\t\treturn true;
\t}

\tstd::string raw_ref;

\tif (policy_type_string.substr(1, 1) == USER_DE_KEY && policy_type_string.size() > 3) {
\t\tuserid_t user_id = std::stoi(policy_type_string.substr(3, 4).c_str());
\t\tif (lookup_key_ref(s_de_policies, user_id, &raw_ref)) {
\t\t\tmemcpy(policy, raw_ref.data(), raw_ref.size());
\t\t} else {
\t\t\treturn false;
\t\t}
\t} else if (policy_type_string.substr(1, 1) == USER_CE_KEY && policy_type_string.size() > 3) {
\t\tuserid_t user_id = std::stoi(policy_type_string.substr(3, 4).c_str());
\t\tif (lookup_key_ref(s_ce_policies, user_id, &raw_ref)) {
\t\t\tmemcpy(policy, raw_ref.data(), raw_ref.size());
\t\t} else {
\t\t\treturn false;
\t\t}
\t} else {
\t\tprintf("unknown policy type: %s\\n", descriptor);
\t\treturn false;
\t}
\treturn true;
}
"""


def patch_decrypt_cpp(path: Path) -> None:
    text = path.read_text()
    start_marker = "static bool lookup_ref_key_internal("
    end_marker = '\nextern "C" bool Decrypt_DE()'
    s_idx = text.find(start_marker)
    e_idx = text.find(end_marker)
    assert s_idx != -1, f"Missing start marker in {path}"
    assert e_idx != -1 and e_idx > s_idx, f"Missing end marker in {path}"
    old_block = text[s_idx:e_idx]
    assert "UserPolicies" in old_block and "it->second.internal.key_raw_ref" in old_block, (
        "Unexpected Decrypt.cpp structure (expected android-14.1 UserPolicies)"
    )
    assert "lookup_ref_key" in old_block and "lookup_ref_tar" in old_block, (
        "Missing lookup_ref_key/lookup_ref_tar inside matched Decrypt.cpp block"
    )
    path.write_text(text[:s_idx] + DECRYPT_NEW_BLOCK + text[e_idx:])


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(f"Usage: {sys.argv[0]} <path/to/system/vold>")
    vold = Path(sys.argv[1])
    assert vold.is_dir(), f"Not a directory: {vold}"

    (vold / "fscrypt_policy.h").write_text(FSCRYPT_POLICY_H)
    (vold / "fscrypt_policy.cpp").write_text(FSCRYPT_POLICY_CPP)
    (vold / "fscryptpolicyget.cpp").write_text(FSCRYPT_POLICY_GET_CPP)
    patch_decrypt_cpp(vold / "Decrypt.cpp")
    print("Patched system/vold fscrypt union API (fscrypt_policy.{h,cpp}, fscryptpolicyget.cpp, Decrypt.cpp)")


if __name__ == "__main__":
    main()
