#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
OUT_APK="${1:-$REPO_ROOT/static/kadr-tv.apk}"
if [[ "$OUT_APK" != /* ]]; then
  OUT_APK="$REPO_ROOT/$OUT_APK"
fi

SDK_DIR="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-/usr/local/lib/android/sdk}}"
if [[ ! -d "$SDK_DIR" ]]; then
  echo "Error: Android SDK not found at $SDK_DIR" >&2
  exit 1
fi

BUILD_TOOLS_DIR="$(find "$SDK_DIR/build-tools" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -n 1)"
if [[ -z "$BUILD_TOOLS_DIR" ]]; then
  echo "Error: No Android build-tools found under $SDK_DIR/build-tools" >&2
  exit 1
fi

if [[ -f "$SDK_DIR/platforms/android-34/android.jar" ]]; then
  ANDROID_JAR="$SDK_DIR/platforms/android-34/android.jar"
else
  ANDROID_JAR="$(find "$SDK_DIR/platforms" -name android.jar | sort -V | tail -n 1)"
fi
if [[ -z "$ANDROID_JAR" || ! -f "$ANDROID_JAR" ]]; then
  echo "Error: No android.jar found under $SDK_DIR/platforms" >&2
  exit 1
fi

echo "Using SDK: $SDK_DIR"
echo "Using build-tools: $BUILD_TOOLS_DIR"
echo "Using platform: $ANDROID_JAR"

BUILD_DIR="$(mktemp -d)"
trap 'rm -rf "$BUILD_DIR"' EXIT
mkdir -p "$BUILD_DIR/gen" "$BUILD_DIR/classes" "$BUILD_DIR/dex" "$(dirname "$OUT_APK")"

# 1. Compile resources
"$BUILD_TOOLS_DIR/aapt2" compile \
  --dir "$SCRIPT_DIR/res" \
  -o "$BUILD_DIR/res.zip"

# 2. Link resources & AndroidManifest.xml
"$BUILD_TOOLS_DIR/aapt2" link \
  -o "$BUILD_DIR/unaligned.apk" \
  -I "$ANDROID_JAR" \
  --manifest "$SCRIPT_DIR/AndroidManifest.xml" \
  --java "$BUILD_DIR/gen" \
  --auto-add-overlay \
  "$BUILD_DIR/res.zip"

# 3. Compile Java sources
JAVA_FILES=()
while IFS= read -r f; do
  JAVA_FILES+=("$f")
done < <(find "$SCRIPT_DIR/src" "$BUILD_DIR/gen" -name '*.java')

javac -source 11 -target 11 \
  -classpath "$ANDROID_JAR" \
  -d "$BUILD_DIR/classes" \
  "${JAVA_FILES[@]}"

# 4. Convert .class files to DEX (minSdk 21)
CLASS_FILES=()
while IFS= read -r f; do
  CLASS_FILES+=("$f")
done < <(find "$BUILD_DIR/classes" -name '*.class')

"$BUILD_TOOLS_DIR/d8" \
  --min-api 21 \
  --lib "$ANDROID_JAR" \
  --output "$BUILD_DIR/dex" \
  "${CLASS_FILES[@]}"

# 5. Package classes.dex into APK
(cd "$BUILD_DIR/dex" && zip -q "$BUILD_DIR/unaligned.apk" classes*.dex)

# 6. Align APK
"$BUILD_TOOLS_DIR/zipalign" -f -p 4 "$BUILD_DIR/unaligned.apk" "$BUILD_DIR/aligned.apk"

# 7. Sign APK (uses persistent keystore secret if provided, otherwise generates one)
KEYSTORE_PATH="$BUILD_DIR/kadr.jks"
KS_PASS="${ANDROID_KEYSTORE_PASS:-android}"
KEY_ALIAS="${ANDROID_KEY_ALIAS:-kadr}"
KEY_PASS="${ANDROID_KEY_PASS:-$KS_PASS}"

if [[ -n "${ANDROID_KEYSTORE_BASE64:-}" ]]; then
  printf '%s' "$ANDROID_KEYSTORE_BASE64" | base64 -d > "$KEYSTORE_PATH"
else
  keytool -genkeypair -noprompt \
    -keystore "$KEYSTORE_PATH" \
    -storepass "$KS_PASS" \
    -alias "$KEY_ALIAS" \
    -keypass "$KEY_PASS" \
    -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=Kadr TV,O=Kadr,C=PL"
fi

"$BUILD_TOOLS_DIR/apksigner" sign \
  --ks "$KEYSTORE_PATH" \
  --ks-pass "pass:$KS_PASS" \
  --ks-key-alias "$KEY_ALIAS" \
  --key-pass "pass:$KEY_PASS" \
  --out "$OUT_APK" \
  "$BUILD_DIR/aligned.apk"

"$BUILD_TOOLS_DIR/apksigner" verify --print-certs "$OUT_APK"
rm -f "${OUT_APK}.idsig"
echo "Built APK successfully: $OUT_APK"
