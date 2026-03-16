# Codex Agent Instructions
Project: DIY Product Ingredients Reader

## Project Purpose

This project reads product label images and extracts structured information.

Pipeline:

IMAGE
→ OCR (Tesseract)
→ Text Cleaning
→ Ingredient Detection
→ Nutrition Extraction
→ Structured Output

The long-term goal is to enable reverse-engineering of product formulations and suggest DIY alternatives.

---

# Current Architecture

main.py  
Entry point that runs the parser and prints results.

label_parser.py  
Handles:

- OCR
- Text cleaning
- Ingredient detection
- Nutrition extraction

ingredients.csv  
Ingredient dictionary used for fuzzy matching.

images/label.jpg  
Sample test image.

requirements.txt  
Python dependencies.

---

# Current Working Features

The system currently:

✔ Reads label images with Tesseract  
✔ Cleans noisy OCR text  
✔ Detects possible ingredients  
✔ Extracts some nutrition values  
✔ Uses fuzzy matching for OCR mistakes  
✔ Prints structured output to terminal  

This functionality must remain working.

---

# Known Weak Points

The following areas need improvement:

1. OCR accuracy on low quality labels
2. Separating ingredient section from nutrition facts
3. Ingredient detection reliability
4. Nutrition extraction coverage
5. Handling OCR noise
6. No structured export yet (JSON/CSV)

---

# Immediate Development Goals

Codex should prioritize improvements in this order:

1. Improve OCR preprocessing (contrast, thresholding, etc.)
2. Detect ingredient section more reliably
3. Improve fuzzy ingredient matching
4. Export parsed results to JSON
5. Add confidence scoring for extracted data

---

# Constraints

Codex must follow these rules:

• Preserve current working functionality  
• Do not remove Tesseract OCR unless replacing it with a clearly better method  
• Keep code readable and modular  
• Avoid large rewrites unless necessary  
• Add comments when modifying logic  
• Always test against `images/label.jpg`

---

# Coding Style

Prefer:

Small clear functions  
Readable variable names  
Minimal dependencies  
Standard Python libraries when possible  

Avoid:

Overengineering  
Large frameworks  
Breaking working code

---

# Expected Output Behavior

Running:


Should always:

1. Run OCR on the sample image
2. Print cleaned text
3. Print detected ingredients
4. Print detected nutrition values

---

# Testing Requirement

Any changes must still work with:


The script must not crash when run locally.

---

# Long Term Vision

Future versions may include:

• DIY recipe suggestions  
• Cost analysis vs store product  
• Ingredient risk analysis  
• Mobile photo capture  
• UI interface  
• Reverse engineering formulas

---

# Development Strategy

When improving code:

1. Understand current behavior first
2. Make incremental improvements
3. Test with the sample label
4. Preserve working features
5. Document changes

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
