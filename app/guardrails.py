# """Safety rules live here, in code. The LLM cannot override them."""
# ALIASES = {"peanuts": "peanut", "nuts": "tree_nut", "tree nuts": "tree_nut", "milk": "dairy",
#            "lactose": "dairy", "eggs": "egg", "wheat": "gluten", "prawn": "shellfish", "soya": "soy"}

# def normalize(allergens):
#     out = {ALIASES.get(a.strip().lower(), a.strip().lower()) for a in allergens}
#     if "nuts" in {a.strip().lower() for a in allergens}: out.add("peanut")
#     return sorted(out)

# def violation(user, dish):
#     bad = set(user.allergens) & set(dish.allergens)
#     if bad: return f"contains your allergen: {', '.join(sorted(bad))}"
#     if user.diet == "veg" and dish.veg_type != "veg": return "not vegetarian"
#     if user.diet == "jain" and not (dish.veg_type == "veg" and dish.jain_friendly): return "not Jain-friendly"
#     if user.diet == "eggetarian" and dish.veg_type == "nonveg": return "not eggetarian"
#     return None



# gemini testing


"""Safety rules live here, in code. The LLM cannot override them."""

ALIASES = {
    # Peanut (English + Hindi / Marathi / Gujarati / Tamil / Kannada)
    "peanuts": "peanut", "groundnut": "peanut", "groundnuts": "peanut",
    "shengdana": "peanut", "singdana": "peanut", "moongfali": "peanut",
    "mungfali": "peanut", "shenga": "peanut", "verkadalai": "peanut", "satay": "peanut",

    # Tree nuts
    "nuts": "tree_nut", "nut": "tree_nut", "tree nut": "tree_nut", "tree nuts": "tree_nut",
    "tree-nut": "tree_nut", "tree-nuts": "tree_nut", "tree_nuts": "tree_nut",
    "almond": "tree_nut", "almonds": "tree_nut", "badam": "tree_nut",
    "cashew": "tree_nut", "cashews": "tree_nut", "kaju": "tree_nut",
    "walnut": "tree_nut", "walnuts": "tree_nut", "akhrot": "tree_nut",
    "pistachio": "tree_nut", "pistachios": "tree_nut", "pista": "tree_nut",
    "hazelnut": "tree_nut", "hazelnuts": "tree_nut", "pecan": "tree_nut", "pecans": "tree_nut",

    # Dairy
    "milk": "dairy", "lactose": "dairy", "doodh": "dairy", "dudh": "dairy",
    "paneer": "dairy", "ghee": "dairy", "butter": "dairy", "cheese": "dairy",
    "cream": "dairy", "malai": "dairy", "curd": "dairy", "dahi": "dairy",
    "yogurt": "dairy", "yoghurt": "dairy", "lassi": "dairy", "whey": "dairy", "casein": "dairy",

    # Egg
    "eggs": "egg", "anda": "egg", "ande": "egg", "mayo": "egg", "mayonnaise": "egg",

    # Gluten
    "wheat": "gluten", "maida": "gluten", "atta": "gluten",
    "barley": "gluten", "rye": "gluten", "seitan": "gluten",

    # Soy
    "soya": "soy", "soybean": "soy", "soybeans": "soy", "soyabean": "soy",
    "tofu": "soy", "edamame": "soy",

    # Shellfish
    "prawn": "shellfish", "prawns": "shellfish", "shrimp": "shellfish", "shrimps": "shellfish",
    "crab": "shellfish", "crabs": "shellfish", "lobster": "shellfish",
    "jhinga": "shellfish", "kolambi": "shellfish", "shell fish": "shellfish",
}

def normalize(allergens):
    """Map English, plural, and Indian-language allergen names to canonical keys."""
    raw = {str(a).strip().lower() for a in (allergens or []) if a and str(a).strip()}
    out = set()
    for item in raw:
        key = item.replace("-", " ").replace("_", " ")
        canonical = ALIASES.get(item) or ALIASES.get(key) or ALIASES.get(key.replace(" ", "_")) or item
        out.add(canonical)
    # Generic "nut" / "nuts" covers both tree nuts and peanuts for safety
    if raw & {"nut", "nuts"}:
        out.update({"tree_nut", "peanut"})
    return sorted(out)

def violation(user, dish):
    """Return a plain-English block reason if the dish breaks diet or allergen rules, else None."""
    user_algs = set(normalize(user.allergens))
    dish_algs = set(normalize(dish.allergens))
    bad = user_algs & dish_algs
    if bad:
        return f"contains your allergen: {', '.join(sorted(bad))}"
    if user.diet == "veg" and dish.veg_type != "veg":
        return "not vegetarian"
    if user.diet == "jain" and not (dish.veg_type == "veg" and dish.jain_friendly):
        return "not Jain-friendly"
    if user.diet == "eggetarian" and dish.veg_type == "nonveg":
        return "not eggetarian"
    return None