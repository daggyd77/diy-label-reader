# DIY Reader Android TWA Proof of Concept

This folder contains a minimal Android Trusted Web Activity scaffold that launches the hosted PWA at:

- `https://diy-label-reader.onrender.com`

## Project Structure

- `settings.gradle`
- `build.gradle`
- `gradle.properties`
- `app/build.gradle`
- `app/src/main/AndroidManifest.xml`
- `app/src/main/res/`

The wrapper is intentionally thin and does not duplicate parser, OCR, barcode, merge, or recipe logic.

## Prerequisites

- Android Studio Koala or newer recommended
- Android SDK Platform 35
- Android Build Tools installed through Android Studio
- JDK 17
- Google Chrome on the test device or emulator

## Open In Android Studio

1. Open Android Studio.
2. Choose `Open`.
3. Select the `android/` folder in this project.
4. Let Gradle sync and install any requested SDK components.

## Build A Debug APK

From Android Studio:

1. Open the `android/` project.
2. Wait for Gradle sync to finish.
3. Use `Build` -> `Build Bundle(s) / APK(s)` -> `Build APK(s)`.

This environment does not include Gradle or the Android SDK, so the APK build was not executed here.

## Install On A Test Device

USB device:

1. Enable developer options and USB debugging on the Android phone.
2. Connect the phone to the computer.
3. In Android Studio, choose `Run 'app'`.
4. Select the device and install the debug build.

Emulator:

1. Create or start an Android emulator with Chrome installed.
2. Run the `app` configuration from Android Studio.

## What This TWA Scaffold Does

- package name: `com.damiongreen.diyreader`
- app name: `DIY Reader`
- start URL: `https://diy-label-reader.onrender.com`
- launches the hosted PWA through a Trusted Web Activity wrapper

## What Is Still Pending

- final Digital Asset Links verification
- final signing certificate fingerprint values
- real-device validation of camera upload and barcode scanning inside the TWA

Until domain verification is configured, the wrapper remains a proof of concept and should be treated as a test build only.

## Getting The SHA-256 Fingerprint Later

When you are ready to verify the domain:

1. Open the `android/` project in Android Studio.
2. Run the Gradle `signingReport` task.
3. Copy the `SHA-256` value for the signing config you plan to use.

Alternative command if Gradle tooling is available:

- `./gradlew signingReport`

The hosted app expects that fingerprint in colon-separated form through:

- `TWA_SHA256_CERT_FINGERPRINTS`
