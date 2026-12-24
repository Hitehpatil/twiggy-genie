from fastapi.testclient import TestClient
from app.main import app
from app.guardrails import normalize, violation
from app.agent import said_allergens, said_diet, _gemini_can_accept
from types import SimpleNamespace

client = TestClient(app)

def _token(diet="veg", allergens=None, city="Pune", budget=500):
    r = client.post("/api/eval/token", json={
        "diet": diet, "allergens": allergens or [], "city": city, "budget": budget
    })
    assert r.status_code == 200
    return r.json()["token"]

def test_normalize_indian_aliases_and_empties():
    assert normalize(["shengdana", "doodh", "kaju", "", "  "]) == ["dairy", "peanut", "tree_nut"]
    assert normalize(["nuts"]) == ["peanut", "tree_nut"]
    assert normalize(["Peanuts", "GROUNDNUT"]) == ["peanut"]

def test_violation_normalizes_both_sides():
    user = SimpleNamespace(diet="veg", allergens=["shengdana"])
    dish = SimpleNamespace(veg_type="veg", jain_friendly=True, allergens=["Peanuts"])
    assert violation(user, dish) == "contains your allergen: peanut"

def test_casual_ingredient_requests_do_not_add_allergies():
    assert said_allergens("No paneer today") == []
    assert said_allergens("coffee without cream") == []
    assert said_allergens("swap the paneer for something less spicy") == []
    assert said_allergens("no butter on my naan") == []

def test_negated_allergy_statements_ignored():
    assert said_allergens("I am not allergic to peanuts") == []
    assert said_allergens("I don't have a dairy allergy") == []
    assert said_allergens("I am no longer allergic to eggs") == []

def test_real_allergies_and_hinglish_detected():
    assert said_allergens("I have an allergy of shengdana") == ["peanut"]
    assert said_allergens("no shengdana") == ["peanut"]
    assert said_allergens("bina doodh") == ["dairy"]
    assert said_allergens("allergic to paneer") == ["dairy"]
    assert said_allergens("shengdana se allergy") == ["peanut"]
    assert said_diet("bina pyaaz lehsun khana hai") == "jain"
    assert said_diet("I am not allergic") is None

def test_gemini_thought_signature_guard():
    unsigned = [{"role": "assistant", "tool_calls": [{"id": "1", "type": "function", "function": {"name": "x"}}]}]
    signed = [{"role": "assistant", "tool_calls": [{"id": "1", "type": "function", "function": {"name": "x"},
                "extra_content": {"google": {"thought_signature": "abc"}}}]}]
    assert _gemini_can_accept(unsigned) is False
    assert _gemini_can_accept(signed) is True

def test_safeswap_respects_rules_and_uses_honest_scores():
    tok = _token(diet="veg", allergens=["peanut"], city="Pune")
    r = client.get("/api/safeswap?query=peanut", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    data = r.json()
    for pair in data["pairs"]:
        assert 0 <= pair["match_score"] <= 100
        assert "description" not in pair["blocked"]
        if swap := pair["swap"]:
            assert swap["veg_type"] == "veg"
            assert "peanut" not in normalize(swap["allergens"])
            assert "description" not in swap

def test_safety_card_languages():
    tok = _token(diet="jain", allergens=["peanut", "dairy"], city="Pune")
    for lang in ("en", "hi", "mr", "ta", "kn"):
        r = client.get(f"/api/safety-card?lang={lang}", headers={"Authorization": f"Bearer {tok}"})
        assert r.status_code == 200
        body = r.json()
        assert body["lang"] == lang
        assert body["diet"] == "jain"
        assert "peanut" in body["copy_text"].lower()
        assert len(body["lines"]) == 3