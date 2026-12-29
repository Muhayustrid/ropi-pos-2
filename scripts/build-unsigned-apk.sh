#!/bin/zsh
# Build an unsigned, zipaligned ROPI POS 2 release APK into ~/ropi-pos-2-apk-release/
# ready to be signed interactively by the operator via:
#   ~/ropi-pos-2-apk-release/sign.sh <versi>
set -e -o pipefail

SCRIPT_DIR="${0:A:h}"
APP_ROOT="${SCRIPT_DIR:h}"
ANDROID_DIR="$APP_ROOT/android-capacitor"
OUT_DIR="${ROPI_POS2_RELEASE_DIR:-$HOME/ropi-pos-2-apk-release}"

SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}}"
export ANDROID_HOME="$SDK"
export ANDROID_SDK_ROOT="$SDK"
BT=""
for dir in "$SDK"/build-tools/*(NnOn); do
  if [[ -x "$dir/zipalign" && -x "$dir/aapt2" ]]; then
    BT="$dir"
    break
  fi
done
[[ -n "$BT" ]] || { printf 'Android SDK build-tools (zipalign/aapt2) tidak ditemukan di: %s\n' "$SDK" >&2; exit 1; }

if [[ -d '/Applications/Android Studio.app/Contents/jbr/Contents/Home' ]]; then
  export JAVA_HOME='/Applications/Android Studio.app/Contents/jbr/Contents/Home'
fi

(
  cd "$ANDROID_DIR"
  ./gradlew assembleRelease -PunsignedRelease
)

UNSIGNED="$ANDROID_DIR/app/build/outputs/apk/release/app-release-unsigned.apk"
[[ -f "$UNSIGNED" ]] || { printf 'APK unsigned tidak ditemukan: %s\n' "$UNSIGNED" >&2; exit 1; }

badging=$("$BT/aapt2" dump badging "$UNSIGNED")
package_pattern="^package: name='id[.]ropi[.]pos2' versionCode='([1-9][0-9]{0,9})' versionName='([^']+)'"
if [[ ! "$badging" =~ $package_pattern ]]; then
  printf 'Gagal membaca versi dari APK unsigned: %s\n' "$UNSIGNED" >&2
  exit 1
fi
CODE="${match[1]}"
VERSION="${match[2]}"

mkdir -p "$OUT_DIR"
ALIGNED="$OUT_DIR/ROPI-POS-2-$VERSION-aligned.apk"
"$BT/zipalign" -p -f 4 "$UNSIGNED" "$ALIGNED"
"$BT/zipalign" -c 4 "$ALIGNED"

printf 'APK unsigned & aligned siap (v%s, code %s):\n  %s\n\nTanda tangani di Terminal:\n  %s/sign.sh %s\n' \
  "$VERSION" "$CODE" "$ALIGNED" "$OUT_DIR" "$VERSION"
