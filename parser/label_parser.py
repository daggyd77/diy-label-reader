import cv2
import pytesseract
import re
import csv
import os
import json
from rapidfuzz import process


class LabelParser:

    def __init__(self, image_path, ingredient_csv=None):
        self.image_path = image_path
        self.ingredient_csv = ingredient_csv

        self.raw_text = ""
        self.cleaned_text = ""
        self.ingredients_db = []
        self.ingredient_aliases = {}
        self.ingredient_metadata = {}

        self.load_ingredients()
        self.load_ingredient_metadata()
        self.read_image()
        self.clean_text()

    # -------------------------
    # Load ingredient database
    # -------------------------
    def normalize_ingredient_term(self, term):

        term = term.strip().lower()
        term = re.sub(r"[^a-z0-9\s]", " ", term)
        term = re.sub(r"\s+", " ", term)

        return term.strip()

    def get_default_ingredient_synonyms(self):

        return {
            "water": ["purified water"],
            "sugar": ["cane sugar", "brown sugar", "white sugar"],
            "salt": ["sea salt"],
            "citric acid": ["citricacid"],
            "corn syrup": [],
            "high fructose corn syrup": ["hfcs"],
            "natural flavor": ["natural flavors", "natural flavour", "natural flavours"],
            "artificial flavor": ["artificial flavors", "artificial flavour", "artificial flavours"],
            "vegetable oil": ["veg oil", "vegetable oils"],
            "canola oil": [],
            "soybean oil": ["soy oil"],
            "palm oil": [],
            "coconut oil": [],
            "olive oil": [],
            "soy": ["soy lecithin", "soy protein"],
            "whey": ["whey protein"],
            "milk": ["skim milk", "whole milk", "milk powder"],
            "butter": [],
            "cream": [],
            "flour": ["wheat flour", "enriched flour"],
            "yeast": [],
            "vinegar": [],
            "monosodium glutamate": ["msg"],
            "maltodextrin": [],
            "dextrose": [],
            "glucose syrup": [],
            "fructose": [],
            "sodium benzoate": [],
            "potassium sorbate": [],
            "ascorbic acid": ["vitamin c"],
            "malic acid": [],
            "lactic acid": [],
            "xanthan gum": [],
            "guar gum": [],
            "cellulose gum": [],
            "pectin": [],
            "lecithin": ["soy lecithin", "sunflower lecithin"],
            "cocoa": ["cocoa powder"],
            "vanilla extract": ["vanilla"],
            "honey": [],
            "molasses": [],
            "oat flour": [],
            "rice flour": [],
            "corn starch": ["cornstarch"],
            "baking soda": ["sodium bicarbonate"],
            "baking powder": [],
            "calcium carbonate": [],
            "caramel color": ["caramel colour"],
            "red 40": [],
            "yellow 5": [],
            "yellow 6": []
        }

    def load_ingredient_metadata(self):

        metadata_path = (
            os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            + os.sep + "data" + os.sep + "ingredient_metadata.json"
        )

        if not os.path.exists(metadata_path):
            self.ingredient_metadata = {}
            return

        try:
            with open(metadata_path, "r", encoding="utf-8") as f:
                metadata = json.load(f)
        except (OSError, json.JSONDecodeError):
            self.ingredient_metadata = {}
            return

        if isinstance(metadata, dict):
            self.ingredient_metadata = metadata
        else:
            self.ingredient_metadata = {}

    def add_ingredient_entry(self, canonical_name, synonyms=None):

        canonical_name = self.normalize_ingredient_term(canonical_name)
        if not canonical_name:
            return

        terms = [canonical_name]
        if synonyms:
            terms.extend(synonyms)

        for term in terms:
            normalized_term = self.normalize_ingredient_term(term)
            if not normalized_term:
                continue

            self.ingredient_aliases[normalized_term] = canonical_name
            if normalized_term not in self.ingredients_db:
                self.ingredients_db.append(normalized_term)

            compact_term = normalized_term.replace(" ", "")
            if compact_term and compact_term != normalized_term:
                self.ingredient_aliases[compact_term] = canonical_name
                if compact_term not in self.ingredients_db:
                    self.ingredients_db.append(compact_term)

    def load_ingredients(self):

        ingredient_map = self.get_default_ingredient_synonyms()

        if self.ingredient_csv and os.path.exists(self.ingredient_csv):

            with open(self.ingredient_csv, newline="", encoding="utf-8") as f:
                reader = csv.reader(f)

                for row in reader:
                    if row:
                        ingredient_name = self.normalize_ingredient_term(row[0])
                        if ingredient_name and ingredient_name not in ingredient_map:
                            ingredient_map[ingredient_name] = []

            for canonical_name, synonyms in ingredient_map.items():
                self.add_ingredient_entry(canonical_name, synonyms)

            print(f"Loaded {len(ingredient_map)} canonical ingredients")

        else:
            print("Using built-in ingredient list")

            for canonical_name, synonyms in ingredient_map.items():
                self.add_ingredient_entry(canonical_name, synonyms)

    # -------------------------
    # Improve OCR input quality
    # -------------------------
    def preprocess_image(self, image, enhanced=False):

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

        # Upscale small text so Tesseract has cleaner character edges.
        height, width = gray.shape[:2]
        if max(height, width) < 2000:
            gray = cv2.resize(
                gray,
                None,
                fx=1.6 if enhanced else 1.5,
                fy=1.6 if enhanced else 1.5,
                interpolation=cv2.INTER_CUBIC
            )

        # Light denoising helps reduce speckling without blurring text too much.
        blurred = cv2.GaussianBlur(gray, (3, 3), 0)
        if enhanced:
            # The enhanced pass is only a fallback candidate for tiny nutrition text.
            gray = cv2.addWeighted(gray, 1.15, blurred, -0.15, 0)
        else:
            gray = blurred

        return cv2.threshold(
            gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
        )[1]

    def score_ocr_text(self, text):

        lowered = text.lower()
        keyword_hits = sum(
            1 for keyword in [
                "serving size",
                "calories",
                "sodium",
                "total",
                "ingredients",
                "nutrition facts"
            ]
            if keyword in lowered
        )

        return (keyword_hits * 100) + len(lowered)

    # -------------------------
    # Read image with OCR
    # -------------------------
    def read_image(self):

        image = cv2.imread(self.image_path)

        if image is None:
            raise FileNotFoundError("Could not load image")

        baseline_image = self.preprocess_image(image, enhanced=False)
        enhanced_image = self.preprocess_image(image, enhanced=True)

        baseline_text = pytesseract.image_to_string(baseline_image)
        enhanced_text = pytesseract.image_to_string(enhanced_image)

        if self.score_ocr_text(enhanced_text) > self.score_ocr_text(baseline_text):
            self.raw_text = enhanced_text
        else:
            self.raw_text = baseline_text

        print("\n---- RAW OCR TEXT ----\n")
        print(self.raw_text)

    # -------------------------
    # Clean OCR text
    # -------------------------
    def clean_text(self):

        text = self.raw_text.lower()

        text = re.sub(r"[^a-z0-9\s\.,%():;]", " ", text)
        text = re.sub(r"\s+", " ", text)

        self.cleaned_text = text.strip()

    # -------------------------
    # Detect ingredient section
    # -------------------------
    def get_ingredient_section(self):

        section_text = self.cleaned_text

        start_match = re.search(
            r"\bingredients?\b\s*[:.]?\s*",
            section_text
        )

        if not start_match:
            return section_text, False

        section_text = section_text[start_match.end():]

        end_match = re.search(
            (
                r"\b("
                r"nutrition facts|"
                r"serving size|"
                r"amount per serving|"
                r"calories|"
                r"distributed by|"
                r"must refrigerate|"
                r"keep refrigerated|"
                r"warning|"
                r"contains\s+[a-z]"
                r")\b"
            ),
            section_text
        )

        if end_match:
            section_text = section_text[:end_match.start()]

        section_text = section_text.strip(" ,.")

        if not section_text:
            return self.cleaned_text, False

        return section_text, True

    # -------------------------
    # Normalize candidate phrases
    # -------------------------
    def normalize_candidate_phrase(self, phrase):

        phrase = phrase.strip(" ,.;:")
        phrase = re.sub(r"\s+", " ", phrase)

        return phrase.strip()

    # -------------------------
    # Split ingredient phrases
    # -------------------------
    def get_candidate_phrases(self, ingredient_text):

        phrases = []
        nested_parts = re.findall(r"\(([^()]+)\)", ingredient_text)
        flattened_text = ingredient_text.replace("(", ", ").replace(")", " ")
        parts = re.split(r"[,;]+|\.\s+", flattened_text)
        phrases = []

        for part in parts:
            phrase = self.normalize_candidate_phrase(part)

            if phrase:
                phrases.append(phrase)

        for nested_part in nested_parts:
            nested_subparts = re.split(r"[,;]+|\.\s+", nested_part)
            for nested_phrase in nested_subparts:
                phrase = self.normalize_candidate_phrase(nested_phrase)
                if phrase and phrase not in phrases:
                    phrases.append(phrase)

        return phrases

    # -------------------------
    # Match phrase and subphrases
    # -------------------------
    def match_ingredient_phrases(self, ingredient_text):

        matches = []
        candidate_phrases = self.get_candidate_phrases(ingredient_text)

        for phrase in candidate_phrases:
            normalized_phrase = self.normalize_candidate_phrase(phrase)
            direct_match = process.extractOne(
                normalized_phrase,
                self.ingredients_db,
                score_cutoff=88
            )

            if direct_match:
                canonical_name = self.ingredient_aliases.get(direct_match[0], direct_match[0])

                if (
                    " " in canonical_name
                    and direct_match[0] not in normalized_phrase
                    and direct_match[0].replace(" ", "") not in normalized_phrase.replace(" ", "")
                    and direct_match[1] < 95
                ):
                    continue

                matches.append({
                    "name": canonical_name,
                    "score": round(direct_match[1], 1),
                    "source": "phrase"
                })
                continue

            words = normalized_phrase.split()

            for size in range(min(3, len(words)), 0, -1):
                for start in range(0, len(words) - size + 1):
                    sub_phrase = " ".join(words[start:start + size])

                    if len(sub_phrase) < 4:
                        continue

                    sub_match = process.extractOne(
                        sub_phrase,
                        self.ingredients_db,
                        score_cutoff=90 if size > 1 else 92
                    )

                    if sub_match:
                        canonical_name = self.ingredient_aliases.get(sub_match[0], sub_match[0])

                        if (
                            size == 1
                            and " " in canonical_name
                            and sub_match[0] != sub_phrase
                            and sub_match[0].replace(" ", "") != sub_phrase
                        ):
                            continue

                        matches.append({
                            "name": canonical_name,
                            "score": round(sub_match[1], 1),
                            "source": "subphrase"
                        })

        deduped = {}
        for match in matches:
            current = deduped.get(match["name"])
            if not current or match["score"] > current["score"]:
                deduped[match["name"]] = match

        return list(deduped.values())

    # -------------------------
    # Fallback single-word match
    # -------------------------
    def match_ingredient_words(self, ingredient_text):

        found = []

        for word in ingredient_text.split():
            normalized_word = self.normalize_ingredient_term(word)

            if not normalized_word:
                continue

            match = process.extractOne(
                normalized_word,
                self.ingredients_db,
                score_cutoff=80
            )

            if match:
                matched_term = match[0]
                canonical_name = self.ingredient_aliases.get(matched_term, matched_term)

                # Keep token fallback conservative: allow exact aliases such as
                # "hfcs", but avoid mapping a weak single token to a multi-word
                # ingredient unless the token directly matches the alias form.
                if (
                    " " in canonical_name
                    and matched_term != normalized_word
                    and matched_term.replace(" ", "") != normalized_word
                ):
                    continue

                found.append({
                    "name": canonical_name,
                    "score": round(match[1], 1),
                    "source": "word"
                })

        deduped = {}
        for match in found:
            current = deduped.get(match["name"])
            if not current or match["score"] > current["score"]:
                deduped[match["name"]] = match

        return list(deduped.values())

    # -------------------------
    # Confidence helpers
    # -------------------------
    def get_confidence_label(self, score):

        if score >= 95:
            return "high"
        if score >= 90:
            return "medium"
        return "low"

    def get_parser_warnings(self):

        warnings = []
        raw_length = len(self.raw_text)

        if raw_length:
            noisy_char_count = len(re.findall(r"[^A-Za-z0-9\s\.,:%\n]", self.raw_text))
            noise_ratio = noisy_char_count / raw_length

            if noise_ratio > 0.08:
                warnings.append("OCR text appears noisy; ingredient matches may be incomplete.")

        if len(self.cleaned_text.split()) < 10:
            warnings.append("Very little OCR text was recovered from the label image.")

        nutrition_data = self.extract_nutrition()

        if nutrition_data.get("_warnings"):
            warnings.extend(nutrition_data["_warnings"])

        return warnings

    def validate_nutrition_value(self, key, value):

        ranges = {
            "calories": (0, 2500),
            "total_fat": (0, 100),
            "saturated_fat": (0, 100),
            "trans_fat": (0, 100),
            "cholesterol": (0, 5000),
            "sodium": (0, 10000),
            "total_carbohydrate": (0, 250),
            "dietary_fiber": (0, 100),
            "total_sugars": (0, 250),
            "added_sugars": (0, 100),
            "protein": (0, 100)
        }

        if key not in ranges:
            return True, None

        try:
            numeric_value = float(value)
        except ValueError:
            return False, f"{key.replace('_', ' ').title()} could not be validated."

        minimum, maximum = ranges[key]

        if minimum <= numeric_value <= maximum:
            return True, None

        return False, (
            f"{key.replace('_', ' ').title()} value '{value}' looked implausible and was ignored."
        )

    def extract_serving_size_value(self):

        serving_segment_match = re.search(
            r"serving\s*size\s+(.{0,50}?)(?=\bamount\s+per\s+serving\b|\bcalories\b|[.,])",
            self.cleaned_text
        )

        if not serving_segment_match:
            return None

        serving_segment = serving_segment_match.group(1)
        serving_matches = re.findall(
            r"\d+(?:\.\d+)?\s*(?:fl\s*oz|floz|oz|ml|cup|cups|tbsp|tsp|g|grams?)",
            serving_segment
        )

        if not serving_matches:
            return None

        normalized_matches = [
            re.sub(r"\s+", " ", match).strip()
            for match in serving_matches
        ]

        primary_size = normalized_matches[0]

        if len(normalized_matches) > 1 and "cup" not in primary_size:
            return f"{primary_size} ({normalized_matches[1]})"

        return primary_size

    def extract_gram_based_value(self, label_pattern, key):

        valid_match = re.search(
            rf"{label_pattern}\s*(\d+\.?\d*)\s*g\b",
            self.cleaned_text
        )

        if valid_match:
            candidate_value = valid_match.group(1).strip()
            is_valid, warning = self.validate_nutrition_value(key, candidate_value)
            return candidate_value if is_valid else None, warning

        suspicious_match = re.search(
            rf"{label_pattern}\s*(\d+\.?\d*)([09o])\b",
            self.cleaned_text
        )

        if suspicious_match:
            suspicious_value = suspicious_match.group(1).strip()
            return None, (
                f"{key.replace('_', ' ').title()} may have a misread gram unit and was omitted."
            )

        return None, None

    def extract_ingredient_matches(self):

        ingredient_text, section_found = self.get_ingredient_section()
        phrase_matches = self.match_ingredient_phrases(ingredient_text)

        if phrase_matches:
            matches = phrase_matches
        else:
            matches = self.match_ingredient_words(ingredient_text)

        for match in matches:
            match["confidence"] = self.get_confidence_label(match["score"])
            match["uncertain"] = match["confidence"] == "low"
            match["section_found"] = section_found
            metadata = self.ingredient_metadata.get(match["name"], {})
            match["explanation"] = metadata.get("explanation")
            match["category"] = metadata.get("category")
            match["risk_flags"] = metadata.get("risk_flags", [])

        return matches

    # -------------------------
    # Find ingredients
    # -------------------------
    def extract_ingredients(self):

        return [match["name"] for match in self.extract_ingredient_matches()]

    def build_risk_summary(self, ingredient_matches):

        risk_summary = {}

        for match in ingredient_matches:
            for risk_flag in match.get("risk_flags", []):
                risk_summary.setdefault(risk_flag, [])
                if match["name"] not in risk_summary[risk_flag]:
                    risk_summary[risk_flag].append(match["name"])

        return risk_summary

    def build_diy_suggestion(self, ingredient_matches):

        component_roles = {}

        for match in ingredient_matches:
            category = match.get("category")
            if not category:
                continue

            component_roles.setdefault(category, [])
            if match["name"] not in component_roles[category]:
                component_roles[category].append(match["name"])

        likely_product_type = "general food product"

        if "sweetener" in component_roles:
            if "vitamin/additive" in component_roles or "acidulant" in component_roles:
                likely_product_type = "sweetened beverage"
            else:
                likely_product_type = "sweetened food product"
        elif "oil" in component_roles:
            likely_product_type = "oil-based food product"
        elif "allergen" in component_roles:
            likely_product_type = "allergen-containing food product"

        if not component_roles:
            likely_product_type = "unknown"

        return {
            "likely_product_type": likely_product_type,
            "likely_component_roles": component_roles,
            "diy_notes": [
                "This is a conceptual DIY scaffold, not an exact recipe.",
                "Use detected ingredients as clues to product function."
            ]
        }

    # -------------------------
    # Structured parser output
    # -------------------------
    def to_dict(self):

        ingredient_section, section_found = self.get_ingredient_section()
        ingredient_matches = self.extract_ingredient_matches()
        nutrition_data = self.extract_nutrition()
        risk_summary = self.build_risk_summary(ingredient_matches)
        diy_suggestion = self.build_diy_suggestion(ingredient_matches)

        return {
            "image_path": self.image_path,
            "raw_text": self.raw_text,
            "cleaned_text": self.cleaned_text,
            "ingredient_section_used": ingredient_section if section_found else None,
            "detected_ingredients": [match["name"] for match in ingredient_matches],
            "ingredient_confidence": [
                {
                    "ingredient": match["name"],
                    "score": match["score"],
                    "confidence": match["confidence"]
                }
                for match in ingredient_matches
            ],
            "uncertain_matches": [
                {
                    "ingredient": match["name"],
                    "score": match["score"],
                    "confidence": match["confidence"]
                }
                for match in ingredient_matches
                if match["uncertain"]
            ],
            "ingredient_metadata": [
                {
                    "ingredient": match["name"],
                    "explanation": match["explanation"],
                    "category": match["category"],
                    "risk_flags": match["risk_flags"]
                }
                for match in ingredient_matches
            ],
            "risk_summary": risk_summary,
            "diy_suggestion": diy_suggestion,
            "parser_warnings": self.get_parser_warnings(),
            "extracted_nutrition": {
                key: value for key, value in nutrition_data.items()
                if key != "_warnings"
            }
        }

    def to_json(self):

        return json.dumps(self.to_dict(), indent=2)

    # -------------------------
    # Parse nutrition info
    # -------------------------
    def extract_nutrition(self):

        data = {}
        warnings = []

        standard_patterns = {
            "calories": r"calories\s*(\d{1,4})",
            "cholesterol": r"cholesterol\s*(\d+\.?\d*)\s*mg",
            "sodium": r"sodium\s*(\d+\.?\d*)\s*mg",
            "added_sugars": r"includes\s+(\d+\.?\d*)\s+added\s+sugars?"
        }

        serving_size = self.extract_serving_size_value()
        if serving_size:
            data["serving_size"] = serving_size

        for key, pattern in standard_patterns.items():
            match = re.search(pattern, self.cleaned_text)

            if match:
                candidate_value = match.group(1).strip()
                is_valid, warning = self.validate_nutrition_value(key, candidate_value)

                if is_valid:
                    data[key] = candidate_value
                elif warning:
                    warnings.append(warning)

        gram_fields = {
            "total_fat": r"(?:total\s+fat|fat)",
            "saturated_fat": r"saturated\s+fat",
            "trans_fat": r"trans\s+fat",
            "total_carbohydrate": (
                r"(?:total\s+carbohydrate|total\s+carbohydrates|carbohydrates|carbs?|carb)"
            ),
            "dietary_fiber": r"(?:dietary\s+fiber|fiber)",
            "total_sugars": r"(?:total\s+sugars|sugars)",
            "protein": r"protein"
        }

        for key, label_pattern in gram_fields.items():
            value, warning = self.extract_gram_based_value(label_pattern, key)
            if value is not None:
                data[key] = value
            elif warning:
                warnings.append(warning)

        if warnings:
            data["_warnings"] = warnings

        return data

    # -------------------------
    # Print results
    # -------------------------
    def print_summary(self):

        print("\n---- CLEANED TEXT ----\n")
        print(self.cleaned_text)

        print("\n---- INGREDIENTS ----\n")

        ingredient_matches = self.extract_ingredient_matches()

        if ingredient_matches:
            for i, match in enumerate(ingredient_matches, 1):
                uncertainty_note = " [uncertain]" if match["uncertain"] else ""
                print(
                    f"{i}. {match['name']} "
                    f"({match['confidence']}, {match['score']:.1f}){uncertainty_note}"
                )
        else:
            print("No ingredients detected")

        ingredient_details = [
            match for match in ingredient_matches
            if match["explanation"] or match["category"] or match["risk_flags"]
        ]

        if ingredient_details:
            print("\n---- INGREDIENT DETAILS ----\n")
            for match in ingredient_details:
                print(f"{match['name'].title()}:")
                if match["category"]:
                    print(f"Category: {match['category']}")
                if match["explanation"]:
                    print(f"Explanation: {match['explanation']}")
                if match["risk_flags"]:
                    print(f"Risk Flags: {', '.join(match['risk_flags'])}")
                else:
                    print("Risk Flags: none")
                print()

        risk_summary = self.build_risk_summary(ingredient_matches)

        print("\n---- RISK SUMMARY ----\n")
        if risk_summary:
            for risk_flag, ingredients in risk_summary.items():
                print(f"{risk_flag.title()}: {', '.join(ingredients)}")
        else:
            print("No ingredient risks detected")

        diy_suggestion = self.build_diy_suggestion(ingredient_matches)

        print("\n---- DIY SUGGESTION ----\n")
        print(f"Likely Product Type: {diy_suggestion['likely_product_type']}")

        if diy_suggestion["likely_component_roles"]:
            print("Likely Component Roles:")
            for role, ingredients in diy_suggestion["likely_component_roles"].items():
                print(f"- {role}: {', '.join(ingredients)}")
        else:
            print("Likely Component Roles: none inferred")

        print("DIY Notes:")
        for note in diy_suggestion["diy_notes"]:
            print(f"- {note}")

        print("\n---- NUTRITION ----\n")

        nutrition = self.extract_nutrition()

        if nutrition:
            for k, v in nutrition.items():
                if k == "_warnings":
                    continue
                print(f"{k.title()}: {v}")
        else:
            print("No nutrition data found")

        warnings = self.get_parser_warnings()

        if warnings:
            print("\n---- WARNINGS ----\n")
            for warning in warnings:
                print(f"- {warning}")
