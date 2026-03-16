"""Usage: python tests/evaluate_labels.py

Scans tests/sample_labels/ for label images, runs the existing parser on each
image, saves one JSON result per image in tests/generated/, and prints a short
summary report.

To add a fixture for a new sample label:
1. Add the image to tests/sample_labels/
2. Add an optional matching JSON file to tests/expected/ using the same stem
3. Include detected_ingredients and/or extracted_nutrition in that JSON
"""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import json
import math
import sys


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from parser.label_parser import LabelParser


SAMPLE_LABELS_DIR = PROJECT_ROOT / "tests" / "sample_labels"
GENERATED_DIR = PROJECT_ROOT / "tests" / "generated"
EXPECTED_DIR = PROJECT_ROOT / "tests" / "expected"
CSV_PATH = PROJECT_ROOT / "data" / "ingredients.csv"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


def iter_label_images():
    for path in sorted(SAMPLE_LABELS_DIR.iterdir()):
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS:
            yield path


def evaluate_image(image_path):
    with redirect_stdout(StringIO()):
        parser = LabelParser(str(image_path), ingredient_csv=str(CSV_PATH))
    result = parser.to_dict()

    output_path = GENERATED_DIR / f"{image_path.stem}.json"
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    return {
        "filename": image_path.name,
        "output_path": output_path,
        "ingredients_count": len(result.get("detected_ingredients", [])),
        "nutrition_keys": sorted(result.get("extracted_nutrition", {}).keys()),
        "warnings_count": len(result.get("parser_warnings", [])),
        "uncertain_matches_count": len(result.get("uncertain_matches", [])),
    }


def load_expected_fixture(image_path):
    expected_path = EXPECTED_DIR / f"{image_path.stem}.json"
    if not expected_path.exists():
        return None, expected_path

    with expected_path.open("r", encoding="utf-8") as f:
        return json.load(f), expected_path


def compare_ingredients(actual_result, expected_result):
    actual = set(actual_result.get("detected_ingredients", []))
    expected = set(expected_result.get("detected_ingredients", []))

    if actual == expected:
        return "MATCH"
    if actual & expected:
        return "PARTIAL"
    return "MISMATCH"


def values_close_enough(actual_value, expected_value):
    try:
        actual_num = float(actual_value)
        expected_num = float(expected_value)
    except (TypeError, ValueError):
        return str(actual_value).strip().lower() == str(expected_value).strip().lower()

    return math.isclose(actual_num, expected_num, abs_tol=1.0)


def compare_nutrition(actual_result, expected_result):
    actual = actual_result.get("extracted_nutrition", {})
    expected = expected_result.get("extracted_nutrition", {})

    if not expected:
        return "NOT PROVIDED"

    compared_keys = 0
    matched_keys = 0

    for key, expected_value in expected.items():
        if key not in actual:
            continue

        compared_keys += 1
        if values_close_enough(actual[key], expected_value):
            matched_keys += 1

    if matched_keys == len(expected) and len(actual) == len(expected):
        return "MATCH"
    if matched_keys > 0 or compared_keys > 0:
        return "PARTIAL"
    return "MISMATCH"


def compare_with_expected(image_path, actual_result):
    expected_result, expected_path = load_expected_fixture(image_path)

    if expected_result is None:
        return {
            "expected_path": expected_path,
            "expected_status": "NOT PROVIDED",
            "ingredients_status": None,
            "nutrition_status": None,
            "warnings_status": None,
        }

    return {
        "expected_path": expected_path,
        "expected_status": "PROVIDED",
        "ingredients_status": compare_ingredients(actual_result, expected_result),
        "nutrition_status": compare_nutrition(actual_result, expected_result),
        "warnings_status": "OK",
    }


def main():
    SAMPLE_LABELS_DIR.mkdir(parents=True, exist_ok=True)
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    EXPECTED_DIR.mkdir(parents=True, exist_ok=True)

    image_paths = list(iter_label_images())

    if not image_paths:
        print("No sample label images found in tests/sample_labels/")
        return

    print("---- LABEL EVALUATION ----\n")

    for image_path in image_paths:
        summary = evaluate_image(image_path)
        with summary["output_path"].open("r", encoding="utf-8") as f:
            actual_result = json.load(f)
        comparison = compare_with_expected(image_path, actual_result)
        nutrition_text = ", ".join(summary["nutrition_keys"]) or "none"

        print(f"Filename: {summary['filename']}")
        print(f"Detected ingredients: {summary['ingredients_count']}")
        print(f"Extracted nutrition keys: {nutrition_text}")
        print(f"Parser warnings: {summary['warnings_count']}")
        print(f"Uncertain matches: {summary['uncertain_matches_count']}")
        print(f"Saved JSON: {summary['output_path']}\n")

        if comparison["expected_status"] == "NOT PROVIDED":
            print("Expected: NOT PROVIDED\n")
            continue

        print(f"{summary['filename']}")
        print(f"ingredients: {comparison['ingredients_status']}")
        print(f"nutrition: {comparison['nutrition_status']}")
        print(f"warnings: {comparison['warnings_status']}\n")


if __name__ == "__main__":
    main()
