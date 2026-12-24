import os
os.environ["DATABASE_URL"] = "sqlite:///test.db"
from app.agent import said_allergens, said_diet

def test_reads_lists_of_allergens():
    assert said_allergens("I'm allergic to peanuts and soy") == ["peanut", "soy"]
    assert said_allergens("no milk, eggs or prawns please") == ["dairy", "egg", "shellfish"]
    assert said_allergens("gluten and dairy free dinner") == ["dairy", "gluten"]
    assert said_allergens("no nuts") == ["peanut", "tree_nut"]
    assert said_allergens("egg fried rice and peanut chikki") == []

def test_reads_only_own_diet():
    assert said_diet("I am vegetarian") == "veg"
    assert said_diet("I'm jain") == "jain"
    assert not said_diet("I'm not vegetarian")
    assert not said_diet("veg food for my friend")