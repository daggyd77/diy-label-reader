# PWA Packaging Readiness

## Current Status

The hosted web app is now installable as a Progressive Web App and remains the primary mobile experience.

Current installability pieces in place:

- `web/static/manifest.webmanifest`
- install icons in `web/static/icons/`
- root-scoped service worker at `web/static/sw.js`
- standalone-friendly metadata in `web/templates/index.html`
- a conservative offline fallback page at `web/static/offline.html`

## What Is Ready

- hosted mobile web experience
- installable PWA shell
- consistent app naming:
  - full name: `Healthy Options Label Reader`
  - short name: `Label Reader`
- consistent theme color:
  - `#1e6f5c`
- home-screen install support on compatible browsers

## What Remains Online-Required

- OCR parsing
- barcode lookup
- OCR/database cross-check
- serving-size display from live results
- recipe framework generation from live parse results

The offline fallback page is intentionally honest about this limitation.

## Pre-Packaging Checklist

- verify HTTPS hosting is enabled in production
- verify install prompt behavior on Android Chrome
- verify standalone mode camera upload still works on target phones
- verify barcode scanning still works in installed mode on target phones
- confirm `manifest.webmanifest` fields remain consistent with product branding
- confirm icon assets are final-branding quality before public release
- test service-worker updates after deployment to avoid stale shell assets

## Android TWA Next Step

For an Android Trusted Web Activity path, the next likely steps are:

1. deploy the hosted app to a stable HTTPS domain
2. configure `TWA_ANDROID_PACKAGE_NAME` and `TWA_SHA256_CERT_FINGERPRINTS`
3. serve `/.well-known/assetlinks.json` from that same domain
4. create the Android wrapper that points at the hosted PWA
5. validate camera upload, barcode scanning, and installed-mode behavior inside TWA

The hosted readiness state today:

- ready:
  - installable PWA manifest
  - stable theme color, naming, icons, start URL, and scope
  - root path for Digital Asset Links hosting
- still pending before TWA verification:
  - final Android package name
  - final app-signing SHA-256 certificate fingerprint(s)
  - production HTTPS domain serving the final hosted app and `assetlinks.json`

The expected hosted path is:

- `https://<your-domain>/.well-known/assetlinks.json`

The fingerprint data needed later will come from the Android app signing certificate used for the TWA wrapper.

## How To Get The SHA-256 Fingerprint

Common options:

1. Android Studio:
   - open the `android/` project
   - run the Gradle `signingReport` task
   - copy the `SHA-256` value for the signing config you will actually use
2. Keytool:
   - `keytool -list -v -keystore <your-keystore> -alias <your-alias>`
   - copy the `SHA256:` value

Use the fingerprint in colon-separated form, for example:

- `AA:BB:CC:DD:...:11`

If multiple fingerprints are needed, provide them as a comma-separated list in:

- `TWA_SHA256_CERT_FINGERPRINTS`

## How To Configure And Verify Asset Links

1. Set the hosted environment values:
   - `TWA_ANDROID_PACKAGE_NAME=com.damiongreen.diyreader`
   - `TWA_SHA256_CERT_FINGERPRINTS=<SHA256 fingerprint>`
2. Deploy the hosted app.
3. Verify the response at:
   - `https://<your-domain>/.well-known/assetlinks.json`
4. Confirm the JSON contains:
   - `namespace: android_app`
   - `package_name: com.damiongreen.diyreader`
   - the expected SHA-256 fingerprint list

If the env vars are missing, the route returns a clear readiness message.
If the fingerprint format is invalid, the route returns a configuration error so the issue is visible before on-device TWA testing.

TWA is the better next step if the product should stay primarily web-hosted.

## Capacitor Next Step

For a Capacitor wrapper path, the next likely steps are:

1. wrap the current hosted or bundled web UI in a Capacitor shell
2. validate camera permissions and file-input behavior on Android
3. decide whether the app should stay server-dependent or bundle more client-side functionality later

Capacitor is the better next step if deeper native device integration is expected later.

## Recommended Next Step

If packaging starts soon, prefer:

1. final hosted beta validation on real phones
2. Android TWA proof-of-concept first
3. only move to Capacitor if native-device needs clearly exceed what TWA can provide
