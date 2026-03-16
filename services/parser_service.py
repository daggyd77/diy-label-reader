from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import json

from parser.label_parser import LabelParser


BASE_DIR = Path(__file__).resolve().parent.parent
CSV_PATH = BASE_DIR / "data" / "ingredients.csv"
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_PATH = OUTPUT_DIR / "parsed_label.json"


def parse_image_to_dict(image_path):
    image_path = Path(image_path)

    if not image_path.exists():
        raise FileNotFoundError(f"Image file not found at {image_path}")

    parser = LabelParser(str(image_path), ingredient_csv=str(CSV_PATH))
    return parser.to_dict(), parser


def write_parsed_json(parsed_data, output_path=None):
    output_path = Path(output_path) if output_path else OUTPUT_PATH
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as f:
        json.dump(parsed_data, f, indent=2)

    return output_path


def run_parser_for_image(image_path, output_path=None):
    image_path = Path(image_path)
    output_buffer = StringIO()

    with redirect_stdout(output_buffer):
        parsed_data, parser = parse_image_to_dict(image_path)
        print("\n---- PARSED LABEL SUMMARY ----")
        parser.print_summary()

    output_path = write_parsed_json(parsed_data, output_path=output_path)

    summary_text = output_buffer.getvalue()
    summary_text += f"\nJSON saved to: {output_path}\n"

    return summary_text, parsed_data, output_path
