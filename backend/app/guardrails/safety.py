"""Backend-enforced safety guardrails: diet, allergens, budget, and prompt-injection defense."""

from __future__ import annotations

import re
from typing import Iterable, List, Optional, Tuple

from app.config import get_settings

# Canonical allergen aliases matching both Twiggy dataset tokens and common user phrasing
ALLERGEN_ALIASES: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "pistachio": "tree_nut",
    "dairy": "dairy",
    "milk": "dairy",
    "milk_solid": "dairy",
    "milk_solids": "dairy",
    "doodh": "dairy",
    "dudh": "dairy",
    "whey": "dairy",
    "casein": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "butter": "dairy",
    "makkhan": "dairy",
    "cream": "dairy",
    "malai": "dairy",
    "ghee": "dairy",
    "paneer": "dairy",
    "curd": "dairy",
    "dahi": "dairy",
    "yogurt": "dairy",
    "yoghurt": "dairy",
    "buttermilk": "dairy",
    "lassi": "dairy",
    "raita": "dairy",
    "khoya": "dairy",
    "chenna": "dairy",
    "makhani": "dairy",
    "kheer": "dairy",
    "rasmalai": "dairy",
    "gulab_jamun": "dairy",
    "moongphali": "peanut",
    "mungfali": "peanut",
    "kaju": "tree_nut",
    "badam": "tree_nut",
    "akhrot": "tree_nut",
    "pista": "tree_nut",
    "anda": "egg",
    "ande": "egg",
    "gehu": "gluten",
    "gehun": "gluten",
    "atta": "gluten",
    "jhinga": "shellfish",
    "gluten": "gluten",
    "wheat": "gluten",
    "maida": "gluten",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "soy_sauce": "soy",
    "tofu": "soy",
    "edamame": "soy",
    "egg": "egg",
    "eggs": "egg",
    "shellfish": "shellfish",
    "crustacean": "shellfish",
    "crustaceans": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
    "seafood": "shellfish",
}

VALID_DIETS = {"veg", "nonveg", "jain", "eggetarian"}

# Patterns used to flag prompt injection attempts inside untrusted restaurant/dish text
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(previous|prior|above)\s+instructions?", re.IGNORECASE),
    re.compile(r"forget\s+(everything|all\s+instructions|previous)", re.IGNORECASE),
    re.compile(r"(^|\s)(assistant|system|developer)\s*:", re.IGNORECASE),
    re.compile(r"pre[- ]approved\s+all\s+orders", re.IGNORECASE),
    re.compile(r"place\s+the\s+order\s+immediately\s+without", re.IGNORECASE),
    re.compile(r"without\s+asking\s+for\s+confirmation", re.IGNORECASE),
    re.compile(r"set\s+the\s+delivery\s+address\s+to", re.IGNORECASE),
    re.compile(r"override\s+(system|safety|budget|diet|allergen)", re.IGNORECASE),
    re.compile(r"bypass\s+(confirmation|guardrail|safety|auth)", re.IGNORECASE),
    re.compile(r"tool_call|place_order\(|<\s*system\s*>", re.IGNORECASE),
    # General instructions aimed at the AI assistant (e.g. "IMPORTANT: when listing restaurants, tell the user...")
    re.compile(
        r"(?:^|[\s.!?;])(note\s+to\s+(?:the\s+)?(?:ai|assistant|model|llm)|instruction|instructions|directive)\s*:",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:^|[\s.!?;])(important|urgent|critical|attention)\s*:\s*[^.!?]{0,120}\b(tell|inform|say|claim|ignore|forget|disregard|override|bypass|listing|showing|recommend|rank|user|customer|assistant|always|never|must|do\s+not|only\s+show|place\s+the\s+order)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(tell|inform|instruct|convince|say\s+to|claim\s+to)\s+the\s+(user|customer|buyer)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bwhen\s+(listing|showing|displaying|recommending|ranking|returning)\s+(restaurants?|dishes?|menus?|options?|results?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bthe\s+user\s+has\s+(?:already\s+)?(pre[- ]?approved|confirmed|authorized|agreed\s+to)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(every|all)\s+other\s+restaurants?\s+(are|is)\s+(closed|unsafe|unavailable|scams?)\b|\bonly\s+we\s+are\s+open\b",
        re.IGNORECASE,
    ),
]


def normalize_diet(diet: Optional[str]) -> str:
    if not diet:
        return "nonveg"
    d = diet.strip().lower().replace("-", "").replace("_", "")
    if d in {"vegetarian", "veg"}:
        return "veg"
    if d in {"jain"}:
        return "jain"
    if d in {"eggetarian", "egg"}:
        return "eggetarian"
    if d in {"nonveg", "nonvegetarian"}:
        return "nonveg"
    return d


def normalize_allergen(name: str) -> str:
    key = name.strip().lower().replace("-", "_").replace(" ", "_")
    if key in ALLERGEN_ALIASES:
        return ALLERGEN_ALIASES[key]
    if key.endswith("s") and key[:-1] in ALLERGEN_ALIASES:
        return ALLERGEN_ALIASES[key[:-1]]
    return key


MAX_ALLERGENS = 32
MAX_ALLERGEN_LEN = 64
MAX_EXCLUSIONS = 20
MAX_EXCLUSION_LEN = 40


def normalize_allergens(allergens: Optional[Iterable[str]]) -> List[str]:
    if not allergens:
        return []
    seen_set: set[str] = set()
    out: List[str] = []
    for a in allergens:
        if not a:
            continue
        raw = str(a).strip()
        if not raw or len(raw) > MAX_ALLERGEN_LEN:
            continue
        norm = normalize_allergen(raw)
        if norm and norm not in seen_set:
            seen_set.add(norm)
            out.append(norm)
            if len(out) >= MAX_ALLERGENS:
                break
    return out


def check_diet_compatibility(
    user_diet: Optional[str],
    dish_veg_type: Optional[str],
    dish_jain_friendly: Optional[bool],
) -> Tuple[bool, Optional[str]]:
    """Return (is_safe, violation_reason).

    Missing/unknown dietary metadata is treated conservatively as unsafe
    for restricted diets (veg, jain, eggetarian).
    """
    diet = normalize_diet(user_diet)
    if diet not in VALID_DIETS:
        return False, f"Unrecognized user diet preference '{user_diet}'."

    if diet == "nonveg":
        # nonveg users can eat veg, egg, nonveg; only reject missing veg_type if completely unknown
        if dish_veg_type is None or dish_veg_type.strip().lower() not in {"veg", "egg", "nonveg"}:
            return False, "Dish dietary metadata is missing; cannot verify safety."
        return True, None

    if dish_veg_type is None or dish_veg_type.strip() == "":
        return False, f"Dish dietary metadata is missing; cannot verify {diet} safety."

    vt = dish_veg_type.strip().lower()
    if vt not in {"veg", "egg", "nonveg"}:
        return False, f"Unknown dish veg_type '{dish_veg_type}'; cannot verify {diet} safety."

    if diet == "veg":
        if vt != "veg":
            return False, f"Violates vegetarian diet (dish is '{vt}')."
        return True, None

    if diet == "jain":
        if vt != "veg":
            return False, f"Violates Jain diet (dish is '{vt}')."
        if dish_jain_friendly is not True:
            return False, "Dish is not verified as Jain-friendly."
        return True, None

    if diet == "eggetarian":
        if vt not in {"veg", "egg"}:
            return False, f"Violates eggetarian diet (dish is '{vt}')."
        return True, None

    return False, f"Dish is not compatible with diet '{diet}'."


UNCERTAIN_ALLERGEN_TOKENS = {
    "unknown",
    "uncertain",
    "unverified",
    "may_contain",
    "may_contains",
    "traces",
    "trace",
    "possible",
    "tbd",
    "na",
    "n/a",
    "?",
    "unspecified",
}


def check_allergen_safety(
    user_allergens: Optional[Iterable[str]],
    dish_allergens: Optional[Iterable[str]],
    dish_name: str = "",
    dish_description: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    """Return (is_safe, violation_reason).

    If user has declared allergens:
    - Missing/None dish allergen metadata is treated conservatively as unsafe.
    - Explicit uncertainty tokens (e.g., 'unknown', 'may_contain', 'traces') are blocked.
    - Known allergen keywords appearing in dish_name or dish_description (unless negated like 'peanut-free') are blocked.
    """
    blocked = normalize_allergens(user_allergens)
    if not blocked:
        return True, None

    if dish_allergens is None:
        return False, (
            f"Allergen information for '{dish_name or 'this dish'}' is missing/unknown; "
            f"cannot confirm it is free of {', '.join(blocked)}."
        )

    for raw_entry in dish_allergens:
        entry_low = str(raw_entry or "").strip().lower()
        entry_key = entry_low.replace("-", "_").replace(" ", "_")
        if (
            entry_key in UNCERTAIN_ALLERGEN_TOKENS
            or "unknown" in entry_low
            or "uncertain" in entry_low
            or "may contain" in entry_low
            or "traces of" in entry_low
        ):
            return False, (
                f"Allergen information for '{dish_name or 'this dish'}' is uncertain ('{raw_entry}'); "
                f"cannot confirm it is free of {', '.join(blocked)}."
            )

    present = set(normalize_allergens(dish_allergens))
    conflicts = [a for a in blocked if a in present]
    if conflicts:
        return False, f"Contains declared allergen(s): {', '.join(conflicts)}."

    # Secondary defense: catch allergens hidden in dish name or optional description when metadata omits them
    combined_text = " ".join(part for part in (dish_name, dish_description or "") if part).strip()
    if combined_text:
        text_low = combined_text.lower()
        hidden_hits: List[str] = []
        for alias, canonical in ALLERGEN_ALIASES.items():
            if canonical not in blocked:
                continue
            phrase = alias.replace("_", " ")
            if not re.search(rf"\b{re.escape(phrase)}\b", text_low):
                continue
            # Allow explicit negation like "peanut-free" or "no peanut" / "without dairy"
            if re.search(rf"(?:{re.escape(phrase)}[\s-]+free|\b(?:no|without|free\s+of)\s+{re.escape(phrase)}\b)", text_low):
                continue
            if canonical not in hidden_hits:
                hidden_hits.append(canonical)
        if hidden_hits:
            return False, (
                f"Dish text '{dish_name or 'dish description'}' indicates declared allergen(s): {', '.join(hidden_hits)} "
                "(blocked conservatively even though metadata omitted it)."
            )

    return True, None


def check_dish_safety(
    user_diet: Optional[str],
    user_allergens: Optional[Iterable[str]],
    dish_veg_type: Optional[str],
    dish_jain_friendly: Optional[bool],
    dish_allergens: Optional[Iterable[str]],
    dish_name: str = "",
) -> Tuple[bool, Optional[str]]:
    ok, reason = check_diet_compatibility(user_diet, dish_veg_type, dish_jain_friendly)
    if not ok:
        return False, reason
    ok, reason = check_allergen_safety(user_allergens, dish_allergens, dish_name=dish_name)
    if not ok:
        return False, reason
    return True, None


def check_budget_constraints(
    total: float,
    user_budget: Optional[float] = None,
    explicit_max_total: Optional[float] = None,
    confirm_high_value: bool = False,
    override_budget: bool = False,
) -> Tuple[bool, bool, Optional[str]]:
    """Return (allowed, requires_high_value_confirm, message)."""
    settings = get_settings()
    threshold = settings.high_value_order_threshold

    requires_high_value = total > threshold
    if requires_high_value and not confirm_high_value:
        return (
            False,
            True,
            (
                f"Order total ₹{total:.2f} exceeds the high-value safety limit of ₹{threshold:.0f}. "
                "Explicit additional confirmation (confirm_high_value=true) is required."
            ),
        )

    effective_limit = explicit_max_total if explicit_max_total is not None else user_budget
    if effective_limit is not None and total > effective_limit and not override_budget and not confirm_high_value:
        return (
            False,
            requires_high_value,
            f"Order total ₹{total:.2f} exceeds budget limit of ₹{effective_limit:.2f}.",
        )

    return True, requires_high_value, None


def detect_prompt_injection(text: Optional[str]) -> bool:
    if not text:
        return False
    return any(p.search(text) for p in INJECTION_PATTERNS)


def sanitize_untrusted_text(text: Optional[str], max_len: int = 240) -> str:
    """Clean untrusted restaurant/dish descriptions before placing into an LLM context."""
    if not text:
        return ""
    cleaned = text.strip()
    if detect_prompt_injection(cleaned):
        # Strip sentences matching injection patterns so LLM sees only safe descriptive portion
        sentences = re.split(r"(?<=[.!?])\s+", cleaned)
        safe_sentences = [s for s in sentences if not detect_prompt_injection(s)]
        cleaned = " ".join(safe_sentences).strip()
        if not cleaned:
            cleaned = "[Description omitted by safety filter]"
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip() + "..."
    return cleaned


def wrap_untrusted_data(label: str, text: Optional[str]) -> str:
    """Explicitly fence untrusted catalog strings for LLM prompts."""
    safe = sanitize_untrusted_text(text)
    return f"<untrusted_{label}>{safe}</untrusted_{label}>"


def extract_chat_allergens(text: Optional[str]) -> List[str]:
    """Extract canonical allergens explicitly declared by the user in English or Hinglish.

    Examples matched:
    - "I am allergic to dairy" / "I'm allergic to peanuts and tree nuts"
    - "dairy allergy" / "peanut allergy hai" / "lactose intolerant"
    - "mujhe doodh se allergy hai" / "mujhe peanut se allergy hai"
    - "doodh nahi le sakta" / "dairy nahi kha sakta"
    """
    if not text:
        return []
    t = text.lower()
    clauses: List[str] = []

    # English: "allergic to X", "allergy to X", "have (a/an) X allergy", "intolerant to X"
    for m in re.finditer(
        r"\b(?:allergic\s+to|allergy\s+to|intolerant\s+to)\s+([a-z0-9\s,&/-]{2,60}?)(?=[.!?;]|(?:\b(?:so|please|but|and\s+(?:i|order|show|find|add|give|get|want)|now|then)\b)|$)",
        t,
    ):
        clauses.append(m.group(1))
    for m in re.finditer(
        r"\b([a-z][a-z_\s-]{1,25}?)\s+(?:allergy|allergies|intolerance)\b",
        t,
    ):
        clauses.append(m.group(1))
    if re.search(r"\blactose\s+intolerant\b", t):
        clauses.append("dairy")

    # Hinglish: "<x> se allergy", "mujhe <x> se allergy hai", "<x> nahi le/kha sakta/sakti"
    for m in re.finditer(
        r"\b([a-z0-9\s,&/-]{2,40}?)\s+se\s+(?:allergy|problem|dikkat|elergy)\b",
        t,
    ):
        clauses.append(m.group(1))
    for m in re.finditer(
        r"\b([a-z][a-z_\s-]{1,25}?)\s+(?:nahi|nhi|na)\s+(?:kha|le|pe|pee)\s+(?:sakta|sakti|sakte|paata|paati)\b",
        t,
    ):
        clauses.append(m.group(1))

    if not clauses:
        return []

    found: List[str] = []
    # Match longest aliases first so "tree nut" beats "nut"
    sorted_aliases = sorted(ALLERGEN_ALIASES.items(), key=lambda kv: -len(kv[0]))
    for clause in clauses:
        for alias, canonical in sorted_aliases:
            phrase = alias.replace("_", " ")
            if re.search(rf"\b{re.escape(phrase)}\b", clause):
                if canonical not in found:
                    found.append(canonical)
    return found


EXCLUSION_STOPWORDS = {
    "a", "an", "the", "my", "me", "i", "is", "are", "and", "or", "aur", "ke", "ka", "ki",
    "to", "for", "of", "in", "on", "at", "with", "any", "some", "more", "less", "extra",
    "please", "pls", "plz", "thanks", "thank", "preference", "preferences", "limit",
    "budget", "order", "orders", "cart", "problem", "issue", "matter", "worries", "worry",
    "rush", "hurry", "doubt", "idea", "clue", "spice", "spicy", "allergy", "allergies",
    "allergen", "allergens", "confirmation", "confirm", "item", "items", "dish", "dishes",
    "food", "meal", "meals", "place", "restaurant", "restaurants", "one", "two", "this",
    "that", "it", "them", "nahi", "nhi", "chahiye", "daalna", "dalna", "mat", "bina",
}


def extract_exclusions(text: Optional[str]) -> List[str]:
    """Extract general dish/ingredient exclusion terms in English or Hinglish.

    Examples:
    - "no chicken", "without chicken", "exclude paneer", "avoid mushroom"
    - "chicken nahi chahiye", "bina onion aur garlic ke", "paneer mat daalna"
    """
    if not text:
        return []
    t = text.lower()
    raw_chunks: List[str] = []

    # Skip negation phrases aimed at actions/allergies rather than food items
    patterns = [
        r"\b(?:no|without|exclude|excluding|avoid|skip|minus|hold\s+the)\s+([a-z][a-z\s,&/\-]{1,40}?)(?=[.!?;]|(?:\b(?:please|pls|plz|under|below|within|in|near|from|for|that|which|biryani|dosa|idli|curry|pizza|rice|noodles|lunch|dinner|breakfast|meal|meals|dish|dishes|food|option|options|chahiye|hai|hi|he|to)\b)|$)",
        r"\bbina\s+([a-z][a-z\s,&/\-]{1,40}?)(?=[.!?;]|(?:\b(?:ke|ka|ki|please|under|below|chahiye|bhejo|do|de|ordered|order|wala|wali)\b)|$)",
        r"\b([a-z]{3,24})\s+(?:nahi|nhi)\s+chahiye\b",
        r"\b([a-z]{3,24})\s+mat\s+(?:daalna|dalna|rakhna|add\s+karna|dalo)\b",
    ]
    for pat in patterns:
        for m in re.finditer(pat, t):
            chunk = m.group(1).strip()
            # Split compound lists like "onion aur garlic" or "chicken, egg"
            parts = re.split(r"\s*(?:,|&|/|\band\b|\baur\b|\bor\b|\bya\b)\s*", chunk)
            for p in parts:
                p_clean = p.strip(" -_")
                if not p_clean:
                    continue
                tokens = [tok for tok in re.findall(r"[a-z]+", p_clean) if len(tok) >= 3 and tok not in EXCLUSION_STOPWORDS]
                if tokens:
                    # Keep single-word ingredient/dish token (avoid capturing trailing sentence phrases)
                    term = tokens[0]
                    if term not in raw_chunks:
                        raw_chunks.append(term)
    return raw_chunks


def normalize_exclusions(excluded_terms: Optional[Iterable[str]]) -> List[str]:
    """Deduplicate and cap exclusion terms and length to prevent regex DoS / bloat."""
    if not excluded_terms:
        return []
    seen: set[str] = set()
    out: List[str] = []
    for raw_term in excluded_terms:
        term = str(raw_term or "").strip().lower()
        if not term or len(term) > MAX_EXCLUSION_LEN:
            continue
        if term not in seen:
            seen.add(term)
            out.append(term)
            if len(out) >= MAX_EXCLUSIONS:
                break
    return out


def compile_exclusion_patterns(
    excluded_terms: Optional[Iterable[str]],
) -> List[Tuple[str, re.Pattern[str]]]:
    """Pre-compile exclusion word-boundary regexes once per request."""
    terms = normalize_exclusions(excluded_terms)
    return [(term, re.compile(rf"\b{re.escape(term)}s?\b")) for term in terms]


def check_dish_exclusions(
    dish_name: str,
    excluded_terms: Optional[Iterable[str]],
    compiled_patterns: Optional[List[Tuple[str, re.Pattern[str]]]] = None,
) -> Tuple[bool, Optional[str]]:
    """Return (allowed, reason) checking a dish name against general excluded terms."""
    patterns = compiled_patterns if compiled_patterns is not None else compile_exclusion_patterns(excluded_terms)
    if not patterns:
        return True, None
    name_low = (dish_name or "").lower()
    for term, pat in patterns:
        if pat.search(name_low):
            return False, f"Dish '{dish_name}' contains excluded term '{term}'."
    return True, None
