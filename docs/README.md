# DIY Product Ingredients Reader

## Overview

The DIY Product Ingredients Reader is a Python tool that reads product label images and extracts structured information from them.

The system uses OCR (Optical Character Recognition) to convert label images into text, then analyzes that text to identify:

- Ingredients
- Nutrition information
- Potential OCR errors

The long-term goal of the project is to enable reverse-engineering of product formulas and support DIY recreation of commercial products.

---

# How It Works

The processing pipeline is:

IMAGE  
→ OCR (Tesseract)  
→ Text Cleaning  
→ Ingredient Matching  
→ Nutrition Extraction  
→ Structured Output

The system uses fuzzy matching to compensate for OCR mistakes and improve ingredient detection.

---

# Current Features

The current prototype supports:

✔ Reading product label images  
✔ Extracting raw OCR text  
✔ Cleaning noisy OCR output  
✔ Detecting potential ingredients  
✔ Extracting basic nutrition values  
✔ Fuzzy matching ingredient names  
✔ Printing structured results to the terminal  

---

# Project Structure
diy_reader
│
├── main.py
├── label_parser.py
├── ingredients.csv
├── requirements.txt
├── README.md
├── AGENTS.md
│
└── images
└── label.jpg


### File Descriptions

**main.py**

Entry point of the application.

Runs the label parser and prints results.

---

**label_parser.py**

Core processing logic.

Handles:

- OCR processing
- Text cleaning
- Ingredient detection
- Nutrition extraction

---

**ingredients.csv**

Dictionary of known ingredients used for fuzzy matching.

Improves detection when OCR text is imperfect.

---

**images/label.jpg**

Sample test image used for development and debugging.

---

**requirements.txt**

Python dependencies required to run the project.

---

# Installation

Install Python dependencies:

pip install -r requirements.txt


Install Tesseract OCR.

Windows download:
https://github.com/tesseract-ocr/tesseract

Verify installation:

tesseract --version


---

# Running the Application

Navigate to the project folder:

cd diy_reader

Run the parser:

python main.py

Run the local web app:

python web/app.py

Production-style WSGI entrypoint:

web.wsgi:application


Example output:

---- RAW OCR TEXT ----

Total Fat 0g
Sodium 50mg
Ingredients: Water, Sugar, Citric Acid

---- CLEANED TEXT ----

water sugar citric acid sodium 50mg

---- INGREDIENTS ----

water

sugar

citric acid

---- NUTRITION ----

Sodium: 50mg
Fat: 0g


---

# Known Limitations

Current limitations include:

- OCR accuracy depends heavily on image quality
- Ingredient detection is basic
- Nutrition extraction is incomplete
- Ingredient section detection is not fully reliable
- No graphical interface yet
- No structured file output yet

---

# Deployment Notes

The hosted web app depends on:

- Python with the packages in `requirements.txt`
- Tesseract OCR installed on the host machine or container
- Tesseract available on system `PATH`

Environment variables supported by the web app:

- `WEB_SESSION_SECRET`
- `WEB_HOST`
- `WEB_PORT`
- `WEB_MAX_UPLOAD_MB`
- `WEB_UPLOAD_DIR`
- `BARCODE_LOOKUP_TIMEOUT_SECONDS`
- `BARCODE_LOOKUP_USER_AGENT`

For local development, safe defaults are used if these are not set.

See `.env.example` for a documented example configuration.

Current run paths:

- Local development web server:
  - `python web/app.py`
- Production WSGI import target:
  - `web.wsgi:application`
- Production server example:
  - `waitress-serve --listen=0.0.0.0:5000 web.wsgi:application`

## PWA Notes

The hosted web app now includes a basic Progressive Web App layer:

- installable web app manifest
- install icons
- a minimal service worker
- an honest offline fallback page that does not claim offline OCR or barcode parsing

Current PWA scope:

- the app is installable on supported mobile browsers
- parsing, barcode lookup, and recipe guidance still require a live server connection
- the service worker is intentionally conservative and does not cache dynamic parsing responses

See `docs/PWA_PACKAGING_READINESS.md` for the current readiness checklist and the next steps for Android TWA or Capacitor-based packaging.

## Android TWA Readiness

The hosted app now includes a clean path for serving Digital Asset Links at:

- `/.well-known/assetlinks.json`

To enable it for a real Android Trusted Web Activity later, configure:

- `TWA_ANDROID_PACKAGE_NAME`
- `TWA_SHA256_CERT_FINGERPRINTS`

Fingerprint format:

- comma-separated SHA-256 certificate fingerprints
- uppercase hex pairs with `:` separators
- example:
  - `AA:BB:CC:...:11,22:33:44:...:FF`

Until those are set for a real signed Android package, the route intentionally reports that TWA verification is not configured yet.

Example with a WSGI server later:

- `waitress-serve --listen=0.0.0.0:5000 web.wsgi:application`
- or another WSGI server that can import `web.wsgi:application`

## Container Build

Build the image:

`docker build -t diy-label-reader .`

Run the container locally:

`docker run --rm -p 5000:5000 --env-file .env.example diy-label-reader`

Notes:

- The container installs `tesseract-ocr` during build.
- The container starts the production entrypoint with `waitress-serve`.
- `WEB_PORT` controls the listen port inside the container.
- `WEB_SESSION_SECRET` should be set to a real secret for any non-local deployment.

---

# Development Goals

Future improvements include:

1. Improved OCR preprocessing
2. Reliable ingredient section detection
3. Expanded ingredient database
4. JSON / CSV export of parsed data
5. Confidence scoring for extracted data
6. Basic user interface
7. Mobile photo support
8. DIY recipe suggestion engine

---

# Vision

The long-term goal of this project is to allow users to:

1. Scan a product label
2. Automatically extract ingredients
3. Understand the product composition
4. Generate DIY alternatives

Example workflow:

Take photo → Detect ingredients → Analyze formulation → Suggest DIY recipe

---

# Author

Prototype built for experimentation with OCR, ingredient parsing, and AI-assisted development workflows.
