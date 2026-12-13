"""Offline checks: python test_fatsecret_mcp.py"""
import datetime as dt

import fatsecret_mcp as f


def test_signature():
    # Worked example from the Twitter OAuth 1.0a docs (HMAC-SHA1, RFC 5849).
    p = {
        "status": "Hello Ladies + Gentlemen, a signed OAuth request!",
        "include_entities": "true",
        "oauth_consumer_key": "xvz1evFS4wEEPTGEFPHBog",
        "oauth_nonce": "kYjzVBB8Y0ZFabxSWbWovY3uYSQ2pTgmZeNu2VS4cg",
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": "1318622958",
        "oauth_token": "370773112-GmHxMAgYyLbNEtIKZeRNFsMKPR9EyMZeS9weJAEb",
        "oauth_version": "1.0",
    }
    sig = f.sign(
        "POST", "https://api.twitter.com/1.1/statuses/update.json", p,
        "kAcSOqF21Fu85e7zjz7ZN2U4ZRhfV3WpwPAoE3Z7kBw", "LswwdoUaIvS8ltyTt5jkRh4J50vUPVVHtR2YPi5kE",
    )
    assert sig == "hCtSmYh+iHYCEqBWrE7C7hYmtUk=", sig


def test_single_item_quirk_and_days():
    assert f._list(None) == [] and f._list({"a": 1}) == [{"a": 1}] and f._list([1, 2]) == [1, 2]
    assert f._date("1970-01-11")[1] == 10
    assert f._date("")[0] == dt.date.today()


def test_tools_with_fake_api():
    calls = []

    def fake(method, user=False, **p):
        calls.append((method, p))
        if method == "food_entries.get.v2":
            e = {"food_entry_id": "1", "meal": "Lunch", "food_entry_name": "Pasta", "food_entry_description": "x", "calories": "300.5",
                 "protein": "10", "carbohydrate": "60", "fat": "2"}
            return {"food_entries": {"food_entry": [e, {**e, "food_entry_id": "2", "calories": "100"}]}}
        if method == "food_entry.create":
            return {"food_entry_id": {"value": "99"}}
        return {"foods": {"food": {"food_id": "5", "food_name": "Apple", "food_description": "Per 100g", "food_type": "Generic"}}}

    f._api = fake
    assert f.search_foods("apple")[0]["name"] == "Apple"  # single result arrives as a bare object
    assert f.get_diary("2026-01-01")["totals"] == {"calories": 400.5, "protein_g": 20.0, "carbs_g": 120.0, "fat_g": 4.0}
    assert f.log_food("5", "7", "Apple", 1.5, "Lunch", "1970-01-02")["food_entry_id"] == "99"
    assert calls[-1][1]["date"] == 1 and calls[-1][1]["meal"] == "lunch"
    try:
        f.log_food("5", "7", "Apple", meal="brunch")
    except f.ToolError:
        pass
    else:
        raise AssertionError("bad meal accepted")


if __name__ == "__main__":
    test_signature()
    test_single_item_quirk_and_days()
    test_tools_with_fake_api()
    print("ok")
