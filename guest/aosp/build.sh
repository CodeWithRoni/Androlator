#!/usr/bin/env bash
# Supply a dedicated and already synced Android 13 AOSP checkout.
set -eo pipefail
project="$(cd "$(dirname "$0")/../.." && pwd)"
cd "${1:?Pass the path to a clean android-13.0.0_r* tree}"
product="$(find build/make device/generic -name sdk_phone_x86_64.mk -print -quit)"
test -n "$product" || { echo "sdk_phone_x86_64 product not found" >&2; exit 1; }
dest=vendor/androlator/home
out="${OUT_DIR:-out}"
if [[ -e "$dest" ]]; then echo "Use a fresh worktree" >&2; exit 1; fi
git -C "$(dirname "$product")" diff --quiet HEAD -- "$(basename "$product")"
mkdir -p "$dest"
cp -r "$project/guest/launcher/src" "$project/guest/launcher/Android.bp" "$dest/"
printf '\nPRODUCT_PACKAGES += AndrolatorHome\nPRODUCT_SYSTEM_PROPERTIES += ro.androlator.version=0.3.0\n' >> "$product"
source build/envsetup.sh
lunch sdk_phone_x86_64-userdebug
m -j"${JOBS:-6}" AndrolatorHome
m -j"${JOBS:-6}" emu_img_zip
mapfile -t images < <(find "$out" -type f -name '*system-images*.zip')
if [[ ${#images[@]} -ne 1 ]]; then echo "Expected one emulator image archive" >&2; exit 1; fi
test -s "$ANDROID_PRODUCT_OUT/system/app/AndrolatorHome/AndrolatorHome.apk"
grep -Fqx 'ro.androlator.version=0.3.0' "$ANDROID_PRODUCT_OUT/system/build.prop"
sha256sum "${images[0]}"
