#!/bin/bash
# Builds app/static/drawer.apk on Debian or Ubuntu with:
#   sudo apt install aapt apksigner zipalign dalvik-exchange libandroid-23-java default-jdk-headless
# The key's password comes from KEYSTORE_PASS, or from the file keystore.pass next to this script.
# Keep drawer.keystore: Android only accepts an update signed with the same key.
set -e
cd "$(dirname "$0")"
JAR=${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar}
rm -rf build && mkdir -p build/gen build/classes
[ -n "$KEYSTORE_PASS" ] || KEYSTORE_PASS=$(cat keystore.pass 2>/dev/null) || true
[ -n "$KEYSTORE_PASS" ] || { echo "Put a password for the signing key in android/keystore.pass first"; exit 1; }
export KEYSTORE_PASS
[ -f drawer.keystore ] || keytool -genkeypair -keystore drawer.keystore -storetype PKCS12 -alias drawer \
  -storepass "$KEYSTORE_PASS" -keyalg RSA -keysize 3072 -validity 18000 -dname "CN=Drawer"
aapt package -f -m -J build/gen -M AndroidManifest.xml -S res -A assets -I "$JAR" -F build/base.apk
javac -nowarn --release 8 -cp "$JAR:libs/zxing-core-3.4.1.jar" -d build/classes $(find src build/gen -name '*.java')
dalvik-exchange --dex --min-sdk-version=21 --output=build/classes.dex build/classes libs/zxing-core-3.4.1.jar
(cd build && aapt add base.apk classes.dex >/dev/null)
zipalign -f 4 build/base.apk build/aligned.apk
apksigner sign --ks drawer.keystore --ks-pass env:KEYSTORE_PASS --min-sdk-version 21 \
  --v1-signing-enabled true --v2-signing-enabled true --out ../app/static/drawer.apk build/aligned.apk
rm -f ../app/static/drawer.apk.idsig
echo "Built app/static/drawer.apk"
