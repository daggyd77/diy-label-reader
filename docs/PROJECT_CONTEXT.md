# Project Context

## Project Name
DIY Product Ingredients Reader

---

# Core Idea

This project aims to read product label images and extract structured ingredient and nutrition information.

The long-term vision is to allow users to:

1. Scan a product label
2. Automatically detect ingredients
3. Understand the product composition
4. Generate DIY alternatives to commercial products

The application is intended as a reverse-engineering tool for consumer products.

---

# Why This Project Exists

Many commercial products contain ingredients that consumers:

• do not recognize  
• cannot easily research  
• cannot recreate themselves  

This tool aims to make product formulas more understandable and reproducible.

It will help users:

• learn how products are formulated  
• identify questionable ingredients  
• estimate DIY alternatives  
• understand nutritional content  

---

# Current System Architecture

Current pipeline:

IMAGE  
→ OCR (Tesseract)  
→ Text Cleaning  
→ Ingredient Detection  
→ Nutrition Extraction  
→ Structured Output

The current system is a working prototype designed for experimentation and iteration.

---

# Current Stage

The project is in **prototype phase**.

Core functionality exists but accuracy and usability need improvement.

Working features:

• OCR reading of label images  
• Text cleaning  
• Basic ingredient detection  
• Basic nutrition extraction  
• Fuzzy matching to correct OCR mistakes  

---

# Key Technical Challenges

Major challenges for this project include:

### OCR Noise
Label images often produce messy OCR text.

### Ingredient Detection
Ingredients must be distinguished from nutrition facts and other text.

### Ingredient Database
Ingredient matching requires a robust dictionary.

### Section Detection
The system must reliably locate the ingredient section of the label.

---

# Immediate Development Goals

Priority improvements:

1. Improve OCR preprocessing
2. Improve ingredient section detection
3. Expand ingredient dictionary
4. Improve fuzzy matching
5. Export structured results (JSON)

These improvements should build on the existing system rather than replacing it entirely.

---

# Future Capabilities

Possible future features include:

### DIY Recipe Generation
Estimate approximate ingredient ratios.

### Ingredient Risk Analysis
Identify additives or controversial ingredients.

### Cost Comparison
Compare store price vs estimated DIY cost.

### Mobile Capture
Allow scanning labels with a phone camera.

### Graphical Interface
Allow image upload and display results visually.

---

# Development Philosophy

The project should evolve incrementally.

Preferred approach:

1. Understand existing behavior
2. Improve weak points
3. Preserve working features
4. Avoid unnecessary rewrites
5. Keep the system simple

---

# Target Outcome

A system that allows a user to:

1. Take a picture of a product label
2. Extract ingredient and nutrition information
3. Understand the product composition
4. Explore DIY alternatives

---

# Example Workflow

User scans label  
↓  
App detects ingredients  
↓  
App analyzes composition  
↓  
App suggests DIY equivalent

---

# Notes for AI Developers

The goal is **not to rewrite the entire system**, but to improve the current prototype gradually.

Focus on:

• OCR accuracy  
• ingredient extraction reliability  
• structured data output  
• maintainability