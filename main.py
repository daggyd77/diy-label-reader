from pathlib import Path
from services.parser_service import OUTPUT_DIR, OUTPUT_PATH, run_parser_for_image

# ----- DEBUG: confirm script is running -----
print("Script started...")

# ----- Set paths -----
BASE_DIR = Path(__file__).resolve().parent
IMAGE_PATH = BASE_DIR / "images" / "label.jpg"
CSV_PATH = BASE_DIR / "data" / "ingredients.csv"

# ----- Check if files exist -----
if not IMAGE_PATH.exists():
    print(f"ERROR: Image file not found at {IMAGE_PATH}")
    exit(1)

if not CSV_PATH.exists():
    print(f"WARNING: Ingredient CSV not found at {CSV_PATH}, using default ingredient list")

# ----- Run parser -----
try:
    summary_text, _, _ = run_parser_for_image(IMAGE_PATH, output_path=OUTPUT_PATH)
    OUTPUT_DIR.mkdir(exist_ok=True)
    print(summary_text, end="")
except Exception as e:
    print("ERROR during parsing:", e)
