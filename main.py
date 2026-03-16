from pathlib import Path
import json
from parser.label_parser import LabelParser

# ----- DEBUG: confirm script is running -----
print("Script started...")

# ----- Set paths -----
BASE_DIR = Path(__file__).resolve().parent
IMAGE_PATH = BASE_DIR / "images" / "label.jpg"
CSV_PATH = BASE_DIR / "data" / "ingredients.csv"
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_PATH = OUTPUT_DIR / "parsed_label.json"

# ----- Check if files exist -----
if not IMAGE_PATH.exists():
    print(f"ERROR: Image file not found at {IMAGE_PATH}")
    exit(1)

if not CSV_PATH.exists():
    print(f"WARNING: Ingredient CSV not found at {CSV_PATH}, using default ingredient list")

# ----- Run parser -----
try:
    parser = LabelParser(str(IMAGE_PATH), ingredient_csv=str(CSV_PATH))
    print("\n---- PARSED LABEL SUMMARY ----")
    parser.print_summary()

    OUTPUT_DIR.mkdir(exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(parser.to_dict(), f, indent=2)

    print(f"\nJSON saved to: {OUTPUT_PATH}")
except Exception as e:
    print("ERROR during parsing:", e)
