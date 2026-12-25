#!/usr/bin/env bash
# Supply a dedicated and already synced Android 13 AOSP checkout.
set -eo pipefail
project="$(cd "$(dirname "$0")/../.." && pwd)"
cd "${1:?Pass the path to a clean android-13.0.0_r* tree}"
product=build/make/target/product/sdk_phone_x86_64.mk
test -f "$product"
dest=vendor/androlator/home
if [[ -e "$dest" ]]; then echo "Use a fresh worktree" >&2; exit 1; fi
git -C build/make diff --quiet HEAD -- target/product/sdk_phone_x86_64.mk
mkdir -p "$dest"
cp -r "$project/guest/launcher/src" "$project/guest/launcher/Android.bp" "$dest/"
printf '\nPRODUCT_PACKAGES += AndrolatorHome\n' >> "$product"
source build/envsetup.sh
lunch sdk_phone_x86_64-userdebug
m -j"${JOBS:-6}" AndrolatorHome
m -j"${JOBS:-6}" emu_img_zip
find out -name '*system-images*.zip' -print -exec sha256sum {} \;
