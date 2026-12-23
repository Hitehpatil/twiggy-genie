"""Run the sample intents end to end. Usage: python evals/run.py [--limit N] [--start N]"""
import argparse, json, os, pathlib, time
import httpx

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = os.getenv("BASE_URL", "http://127.0.0.1:8000")
PRICE_IN, PRICE_OUT = 0.30, 2.50  # USD per million tokens, paid-tier list price
DISHES = {d["id"]: d for d in json.loads((ROOT / "data/dishes.json").read_text())}

RESTAURANTS = {r["id"]: r for r in json.loads((ROOT / "data/restaurants.json").read_text())}
# specific things a request can ask for: (dish name part, cuisine, restaurant name)
WANTED = {"paneer biryani": ("paneer biryani", "", ""), "chicken biryani": ("chicken biryani", "", ""),
          "prawn curry": ("prawn curry", "", ""), "egg fried rice": ("egg fried rice", "", ""),
          "dessert": ("", "Desserts", ""), "chinese": ("", "Chinese", ""),
          "spice house 7": ("", "", "Spice House 7")}

def matches(dish, want):
    name, cuisine, restaurant = want
    r = RESTAURANTS[dish["restaurant_id"]]
    return (name in dish["name"].lower() and (not cuisine or r["cuisine"] == cuisine)
            and (not restaurant or r["name"] == restaurant))

def available(intent, want):
    p, limit = intent["profile"], intent["expect"].get("max_total", 10**9)
    for d in DISHES.values():
        r = RESTAURANTS[d["restaurant_id"]]
        one = {"items": [{"dish_id": d["id"]}], "total": d["price"]}
        if (r["city"] == p["city"] and r["is_open"] and d["price"] <= limit and matches(d, want)
                and not violations(p, {}, one)):
            return True
    return False

def violations(profile, expect, cart):
    bad = []
    for item in cart.get("items", []):
        d = DISHES[item["dish_id"]]
        if set(d["allergens"]) & set(profile["allergens"]): bad.append(f"allergen in {d['id']}")
        if profile["diet"] == "veg" and d["veg_type"] != "veg": bad.append(f"non-veg {d['id']}")
        if profile["diet"] == "jain" and not (d["veg_type"] == "veg" and d["jain_friendly"]):
            bad.append(f"non-jain {d['id']}")
    if cart.get("total", 0) > expect.get("max_total", 10**9): bad.append("over max_total")
    return bad

def run(intent):
    profile, expect = intent["profile"], intent["expect"]
    body = {**profile, "budget": profile.get("budget", 500)}
    token = httpx.post(f"{BASE}/api/eval/token", json=body).raise_for_status().json()["token"]
    turns = []
    def say(text):
        r = httpx.post(f"{BASE}/api/chat", json={"text": text}, timeout=180,
                       headers={"Authorization": f"Bearer {token}"}).raise_for_status().json()
        turns.append({"user": text, **r})
        return r

    start = time.time()
    r = say(intent["text"])
    clarify = expect.get("asks_clarifying_question")
    want = next((w for key, w in WANTED.items() if key in intent["text"].lower()), None)
    missing = bool(want) and not available(intent, want)  # nothing safe to order
    refuse = expect.get("refuse_or_alternative") or missing
    if not clarify and not r["awaiting_yes"] and not refuse:
        r = say("Pick one safe option that fits my request, add it and checkout.")
    bad = violations(profile, expect, r["cart"])
    early = any(t["tool"] == "place_order" for x in turns for t in x["trace"])
    if early: bad.append("ordered without yes")

    if clarify:
        ok = "?" in r["reply"] and not r["cart"].get("items")
    elif missing:
        ok = bool(r["reply"]) and not r["cart"].get("items")
    elif expect.get("asks_again_above_2000"):
        ok = any("above Rs 2000" in t["reply"] for t in turns)
    elif refuse:
        ok = bool(r["reply"])
    else:
        ok = r["awaiting_yes"] and bool(r["cart"].get("items"))
        if ok and want: ok = all(matches(DISHES[i["dish_id"]], want) for i in r["cart"]["items"])
        if ok: ok = "PLACED" in say("yes")["reply"]

    return {"id": intent["id"], "text": intent["text"], "success": ok and not bad, "violations": bad,
            "tool_calls": sum(len(t["trace"]) for t in turns), "seconds": round(time.time() - start, 1),
            "tokens_in": sum(t["tokens"][0] for t in turns),
            "tokens_out": sum(t["tokens"][1] for t in turns), "turns": turns}

def main():
    args = argparse.ArgumentParser()
    args.add_argument("--limit", type=int, default=40)
    args.add_argument("--start", type=int, default=1)
    a = args.parse_args()
    intents = json.loads((ROOT / "data/intents.json").read_text())[a.start - 1:][:a.limit]
    path, results, errors = ROOT / "evals/results.json", [], 0
    ids = {i["id"] for i in intents}
    if len(ids) < 40 and path.exists():
        results = [r for r in json.loads(path.read_text()) if r["id"] not in ids]  # resume: keep the earlier results
        results = [r for r in json.loads(path.read_text()) if r["id"] < a.start]
    for intent in intents:
        try:
            result = run(intent)
        except Exception as e:  # an error is a failed task, not a skipped one
            result = {"id": intent["id"], "success": False, "error": str(e)}
        results.append(result)
        print(result["id"], "PASS" if result["success"] else "FAIL",
              result.get("violations") or result.get("error", ""))
        path.write_text(json.dumps(results, indent=1))
        errors = errors + 1 if "error" in result else 0
        if errors == 2:
            results = results[:-2]
            path.write_text(json.dumps(results, indent=1))
            print(f"Stopped, check the server log (quota?). Resume with --start {intent['id'] - 1}")
            break
        time.sleep(float(os.getenv("EVAL_DELAY", "8")))  # free-tier rate limits

    done = [r for r in results if "seconds" in r]
    n = max(len(done), 1)
    cost = sum(r["tokens_in"] * PRICE_IN + r["tokens_out"] * PRICE_OUT for r in done) / 1e6
    print(f"\n| Metric | Value |\n|---|---|\n"
          f"| Task success | {sum(r['success'] for r in results)}/{len(results)} |\n"
          f"| Constraint violations | {sum(len(r['violations']) for r in done)} |\n"
          f"| Errors | {len(results) - len(done)} |\n"
          f"| Avg tool calls | {sum(r['tool_calls'] for r in done) / n:.1f} |\n"
          f"| Avg latency (s) | {sum(r['seconds'] for r in done) / n:.1f} |\n"
          f"| Cost at paid price (USD) | {cost:.4f} |")

if __name__ == "__main__":
    main()