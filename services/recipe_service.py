from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
import json
import sys

from services.barcode_service import lookup_product_by_barcode
from services.parser_service import parse_image_to_dict
from services.product_merge_service import merge_product_data


BASE_DIR = Path(__file__).resolve().parent.parent
INGREDIENT_ROLES_PATH = BASE_DIR / "data" / "ingredient_roles.json"
PRODUCT_TEMPLATES_PATH = BASE_DIR / "data" / "product_templates.json"
SUBSTITUTION_RULES_PATH = BASE_DIR / "data" / "substitution_rules.json"
DIET_PROFILES_PATH = BASE_DIR / "data" / "diet_profiles.json"


@dataclass
class RecipeFrameworkResult:
    recipe_framework: dict[str, Any]

    def to_dict(self):
        return asdict(self)


def load_json_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}

    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}

    return data if isinstance(data, dict) else {}


def load_ingredient_roles() -> dict[str, Any]:
    return load_json_file(INGREDIENT_ROLES_PATH)


def load_product_templates() -> dict[str, Any]:
    return load_json_file(PRODUCT_TEMPLATES_PATH)


def load_substitution_rules() -> dict[str, Any]:
    return load_json_file(SUBSTITUTION_RULES_PATH)


def load_diet_profiles() -> dict[str, Any]:
    return load_json_file(DIET_PROFILES_PATH)


def normalize_product_type(product_type: str | None) -> str:
    if not product_type:
        return "unknown"
    return product_type.strip().lower()


def extract_detected_ingredients(source_data: dict[str, Any]) -> list[str]:
    if not source_data:
        return []
    return source_data.get("ingredients", []) or source_data.get("detected_ingredients", []) or []


def map_ingredients_to_roles(ingredients: list[str], ingredient_roles: dict[str, Any]) -> tuple[dict[str, list[str]], list[str]]:
    detected_roles = defaultdict(list)
    unmapped_ingredients = []

    for ingredient in ingredients:
        role_entry = ingredient_roles.get(ingredient)
        if not role_entry:
            unmapped_ingredients.append(ingredient)
            continue

        for role in role_entry.get("roles", []):
            if ingredient not in detected_roles[role]:
                detected_roles[role].append(ingredient)

    return dict(detected_roles), unmapped_ingredients


def build_component_list(component_labels: list[str], detected_roles: dict[str, list[str]], template_roles: list[str]) -> list[dict[str, Any]]:
    components = []

    for index, label in enumerate(component_labels):
        role = template_roles[index] if index < len(template_roles) else None
        role_ingredients = detected_roles.get(role, []) if role else []
        components.append({
            "label": label,
            "role": role,
            "detected_ingredients": role_ingredients,
            "present": bool(role_ingredients),
        })

    return components


def normalize_ingredient_name(ingredient: str) -> str:
    return " ".join((ingredient or "").strip().lower().split())


def ingredient_matches_profile(ingredient: str, ingredient_roles_for_item: list[str], profile: dict[str, Any]) -> bool:
    normalized_ingredient = normalize_ingredient_name(ingredient)

    if normalized_ingredient in {
        normalize_ingredient_name(item) for item in profile.get("blocked_ingredients", [])
    }:
        return True

    if any(role in profile.get("blocked_roles", []) for role in ingredient_roles_for_item):
        return True

    for keyword in profile.get("blocked_keywords", []):
        if keyword.lower() in normalized_ingredient:
            return True

    return False


def find_substitution_rule(
    ingredient: str,
    ingredient_roles_for_item: list[str],
    profile_name: str,
    substitution_rules: dict[str, Any],
) -> tuple[dict[str, Any] | None, str | None]:
    ingredient_rule = (substitution_rules.get("ingredients") or {}).get(ingredient)
    if ingredient_rule and profile_name in ingredient_rule.get("profiles", []):
        return ingredient_rule, "ingredient"

    for role in ingredient_roles_for_item:
        role_rule = (substitution_rules.get("roles") or {}).get(role)
        if role_rule and profile_name in role_rule.get("profiles", []):
            return role_rule, "role"

    return None, None


def build_adjusted_components(
    components: list[dict[str, Any]],
    compatibility_map: dict[str, dict[str, Any]],
    suggested_substitutions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    adjusted_components = []

    for component in components:
        restricted_ingredients = [
            ingredient for ingredient in component.get("detected_ingredients", [])
            if ingredient in compatibility_map
        ]
        replacement_notes = [
            item["suggested_alternatives"][0]
            for item in suggested_substitutions
            if item["original_ingredient"] in restricted_ingredients and item["suggested_alternatives"]
        ]

        adjusted_components.append({
            **component,
            "compatible": not restricted_ingredients,
            "restricted_ingredients": restricted_ingredients,
            "replacement_summary": replacement_notes,
        })

    return adjusted_components


def apply_restriction_profile(
    framework: dict[str, Any],
    ingredients: list[str],
    ingredient_roles: dict[str, Any],
    restriction_profile: str | None,
    diet_profiles: dict[str, Any],
    substitution_rules: dict[str, Any],
) -> dict[str, Any]:
    framework["restriction_profile"] = restriction_profile
    framework["suggested_substitutions"] = []
    framework["restriction_notes"] = []
    framework["adjusted_components"] = {
        "base_components": framework.get("base_components", []),
        "optional_components": framework.get("optional_components", []),
    }
    framework["compatibility_warnings"] = []

    if not restriction_profile:
        return framework

    profile = diet_profiles.get(restriction_profile)
    if not profile:
        framework["compatibility_warnings"].append(
            f"Restriction profile '{restriction_profile}' is not defined."
        )
        return framework

    compatibility_map = {}
    suggested_substitutions = []

    for ingredient in ingredients:
        role_entry = ingredient_roles.get(ingredient, {})
        ingredient_roles_for_item = role_entry.get("roles", [])

        if not ingredient_matches_profile(ingredient, ingredient_roles_for_item, profile):
            continue

        rule, rule_source = find_substitution_rule(
            ingredient,
            ingredient_roles_for_item,
            restriction_profile,
            substitution_rules,
        )

        compatibility_map[ingredient] = {
            "ingredient": ingredient,
            "roles": ingredient_roles_for_item,
            "profile": restriction_profile,
        }

        if rule:
            suggested_substitutions.append({
                "original_ingredient": ingredient,
                "trigger": rule_source,
                "suggested_alternatives": list(rule.get("alternatives", [])),
                "confidence": rule.get("confidence", "low"),
                "caution_note": rule.get("caution_note"),
            })
        else:
            framework["compatibility_warnings"].append(
                f"{ingredient} conflicts with the {profile.get('label', restriction_profile)} profile and has no confident substitution rule."
            )

    if compatibility_map:
        framework["restriction_notes"].append(
            f"Framework adjusted for the {profile.get('label', restriction_profile)} profile."
        )
    else:
        framework["restriction_notes"].append(
            f"No direct conflicts were found for the {profile.get('label', restriction_profile)} profile in the detected ingredients."
        )

    for substitution in suggested_substitutions:
        if substitution["confidence"] == "low":
            framework["compatibility_warnings"].append(
                f"{substitution['original_ingredient']} has only a low-confidence substitution suggestion."
            )

    framework["suggested_substitutions"] = suggested_substitutions
    framework["adjusted_components"] = {
        "base_components": build_adjusted_components(
            framework.get("base_components", []),
            compatibility_map,
            suggested_substitutions,
        ),
        "optional_components": build_adjusted_components(
            framework.get("optional_components", []),
            compatibility_map,
            suggested_substitutions,
        ),
    }

    return framework


def infer_framework_confidence(product_type: str, detected_roles: dict[str, list[str]], source_data: dict[str, Any], template: dict[str, Any]) -> str:
    warnings_count = len((source_data or {}).get("parser_warnings", []))
    required_roles = template.get("base_roles", [])
    present_required_roles = [role for role in required_roles if detected_roles.get(role)]

    if product_type == "unknown":
        return "low"
    if warnings_count >= 2:
        return "low"
    if required_roles and len(present_required_roles) == len(required_roles):
        return template.get("confidence", "medium")
    if detected_roles:
        return "medium" if warnings_count == 0 else "low"
    return "low"


def generate_recipe_framework(
    source_data: dict[str, Any],
    restriction_profile: str | None = None,
) -> RecipeFrameworkResult:
    ingredient_roles = load_ingredient_roles()
    product_templates = load_product_templates()
    substitution_rules = load_substitution_rules()
    diet_profiles = load_diet_profiles()

    diy_suggestion = source_data.get("diy_suggestion", {}) if source_data else {}
    product_type = normalize_product_type(diy_suggestion.get("likely_product_type"))
    template = product_templates.get(product_type) or product_templates.get("general food product") or {}

    ingredients = extract_detected_ingredients(source_data)
    detected_roles, unmapped_ingredients = map_ingredients_to_roles(ingredients, ingredient_roles)

    base_components = build_component_list(
        template.get("base_components", []),
        detected_roles,
        template.get("base_roles", []),
    )
    optional_components = build_component_list(
        template.get("optional_components", []),
        detected_roles,
        template.get("optional_roles", []),
    )

    missing_information = list(template.get("missing_information", []))
    if unmapped_ingredients:
        missing_information.append(
            "Functional role is still unknown for: " + ", ".join(unmapped_ingredients[:5])
        )

    confidence = infer_framework_confidence(product_type, detected_roles, source_data, template)

    framework = {
        "product_type": product_type,
        "confidence": confidence,
        "disclaimer": "This is a conceptual DIY framework, not an exact clone recipe or ratio set.",
        "base_components": base_components,
        "optional_components": optional_components,
        "detected_roles": detected_roles,
        "missing_information": missing_information,
        "safety_notes": list(template.get("safety_notes", [])),
    }

    if not ingredients:
        framework["missing_information"].append(
            "Very few ingredients were available, so the framework may be incomplete."
        )

    framework = apply_restriction_profile(
        framework,
        ingredients,
        ingredient_roles,
        restriction_profile,
        diet_profiles,
        substitution_rules,
    )

    return RecipeFrameworkResult(recipe_framework=framework)


def build_recipe_framework_from_parser_output(
    parsed_data: dict[str, Any],
    restriction_profile: str | None = None,
) -> RecipeFrameworkResult:
    return generate_recipe_framework(parsed_data or {}, restriction_profile=restriction_profile)


def build_recipe_framework_from_merged_product(
    merged_result,
    restriction_profile: str | None = None,
) -> RecipeFrameworkResult:
    if hasattr(merged_result, "merged_product"):
        merged_product = merged_result.merged_product
    else:
        merged_product = (merged_result or {}).get("merged_product", {})

    source_data = {
        "ingredients": merged_product.get("ingredients", []),
        "parser_warnings": [],
        "diy_suggestion": {
            "likely_product_type": "general food product"
        }
    }

    ocr_reference = merged_product.get("ocr_reference")
    if isinstance(ocr_reference, dict):
        source_data["parser_warnings"] = ocr_reference.get("parser_warnings", [])
        source_data["diy_suggestion"] = ocr_reference.get("diy_suggestion", source_data["diy_suggestion"])

    return generate_recipe_framework(source_data, restriction_profile=restriction_profile)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(
            "Usage: python -m services.recipe_service <image_path> "
            "[--barcode <barcode>] [--restriction <profile>]"
        )
        return 1

    image_path = argv[1]
    barcode = None
    restriction_profile = None
    if len(argv) >= 4 and argv[2] == "--barcode":
        barcode = argv[3]
        if len(argv) >= 6 and argv[4] == "--restriction":
            restriction_profile = argv[5]
    elif len(argv) >= 4 and argv[2] == "--restriction":
        restriction_profile = argv[3]

    if barcode:
        barcode_result = lookup_product_by_barcode(barcode, include_raw_payload=False)
        ocr_data, _ = parse_image_to_dict(image_path)
        merged = merge_product_data(
            barcode_result=barcode_result,
            ocr_data=ocr_data,
            requested_barcode=barcode,
        )
        recipe_framework = build_recipe_framework_from_merged_product(
            merged,
            restriction_profile=restriction_profile,
        )
    else:
        parsed_data, _ = parse_image_to_dict(image_path)
        recipe_framework = build_recipe_framework_from_parser_output(
            parsed_data,
            restriction_profile=restriction_profile,
        )

    print(json.dumps(recipe_framework.to_dict(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
