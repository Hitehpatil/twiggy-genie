"""Safety rules live here, in code. The LLM cannot override them."""
ALIASES = {"peanuts": "peanut", "nuts": "tree_nut", "tree nuts": "tree_nut", "milk": "dairy",
           "lactose": "dairy", "eggs": "egg", "wheat": "gluten", "prawn": "shellfish", "soya": "soy"}

def normalize(allergens):
    out = {ALIASES.get(a.strip().lower(), a.strip().lower()) for a in allergens}
    if "nuts" in {a.strip().lower() for a in allergens}: out.add("peanut")
    return sorted(out)

def violation(user, dish):
    bad = set(user.allergens) & set(dish.allergens)
    if bad: return f"contains your allergen: {', '.join(sorted(bad))}"
    if user.diet == "veg" and dish.veg_type != "veg": return "not vegetarian"
    if user.diet == "jain" and not (dish.veg_type == "veg" and dish.jain_friendly): return "not Jain-friendly"
    if user.diet == "eggetarian" and dish.veg_type == "nonveg": return "not eggetarian"
    return None