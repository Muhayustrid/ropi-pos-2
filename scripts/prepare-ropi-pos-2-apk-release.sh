#!/bin/bash
# Validate a signed ROPI POS 2 APK and emit release metadata JSON to stdout.
# Usage: scripts/prepare-ropi-pos-2-apk-release.sh <signed.apk>

set -euo pipefail

EXPECTED_PACKAGE="id.ropi.pos2"
MAX_BYTES=$((32 * 1024 * 1024))

die() {
    echo "error: $*" >&2
    exit 1
}

[ "$#" -eq 1 ] || die "usage: $0 <signed.apk>"
apk="$1"
[ -f "$apk" ] || die "file not found: $apk"

size=$(wc -c < "$apk" | tr -d '[:space:]')
[ "$size" -ge 1 ] || die "APK file is empty"
[ "$size" -le "$MAX_BYTES" ] || die "APK is $size bytes; the limit is 32 MiB ($MAX_BYTES bytes)"

sdk="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}}"
[ -d "$sdk/build-tools" ] || die "Android SDK build-tools not found under '$sdk'; set ANDROID_HOME"

apksigner=""
aapt2=""
while IFS= read -r dir; do
    if [ -x "$dir/apksigner" ] && [ -x "$dir/aapt2" ]; then
        apksigner="$dir/apksigner"
        aapt2="$dir/aapt2"
        break
    fi
done < <(find "$sdk/build-tools" -mindepth 1 -maxdepth 1 -type d | sort -Vr)
[ -n "$apksigner" ] || die "no build-tools directory with apksigner and aapt2 under '$sdk/build-tools'"

if command -v shasum >/dev/null; then
    sha_cmd=(shasum -a 256)
elif command -v sha256sum >/dev/null; then
    sha_cmd=(sha256sum)
else
    die "neither shasum nor sha256sum found"
fi
command -v jq >/dev/null || die "jq not found; install it (brew install jq)"

if ! verify_err=$("$apksigner" verify "$apk" 2>&1 >/dev/null); then
    verify_err=$(printf '%s\n' "$verify_err" | grep -v '^WARNING: ' | grep -v '^[[:space:]]*$' | tr '\n' ' ' || true)
    die "APK signature verification failed: ${verify_err:-apksigner exited non-zero}"
fi

badging=$("$aapt2" dump badging "$apk" 2>/dev/null) || die "aapt2 could not read the APK"
package_line=$(printf '%s\n' "$badging" | grep -m1 '^package: ') || die "APK has no package line"
pkg=$(printf '%s\n' "$package_line" | sed -n "s/^package: name='\([^']*\)'.*/\1/p")
version_code=$(printf '%s\n' "$package_line" | sed -n "s/.* versionCode='\([^']*\)'.*/\1/p")
version_name=$(printf '%s\n' "$package_line" | sed -n "s/.* versionName='\([^']*\)'.*/\1/p")

[ "$pkg" = "$EXPECTED_PACKAGE" ] || die "APK package is '${pkg}', expected '${EXPECTED_PACKAGE}'"
case "$version_code" in
    '' | 0* | *[!0-9]*) die "APK versionCode must be a positive integer without leading zeros (got '${version_code}')" ;;
esac
[ "${#version_code}" -le 10 ] || die "APK versionCode exceeds 32-bit signed integer range (got '${version_code}')"
[ "$version_code" -le 2147483647 ] || die "APK versionCode exceeds 2147483647 (got $version_code)"
[ -n "$version_name" ] || die "APK has no versionName"
[ "${#version_name}" -le 64 ] || die "APK versionName exceeds 64 characters"

sha256=$("${sha_cmd[@]}" -- "$apk" | awk '{print $1}')

jq -n \
    --arg package_name "$pkg" \
    --arg version_name "$version_name" \
    --argjson version_code "$version_code" \
    --argjson size_bytes "$size" \
    --arg sha256 "$sha256" \
    '{package_name: $package_name, version_name: $version_name, version_code: $version_code, size_bytes: $size_bytes, sha256: $sha256}'
