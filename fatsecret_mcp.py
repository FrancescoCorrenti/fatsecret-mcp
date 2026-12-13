"""MCP server: search foods and keep a food diary on FatSecret."""
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse as up
import urllib.request as ur
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

API = "https://platform.fatsecret.com/rest/server.api"
AUTH = "https://authentication.fatsecret.com/oauth"
TOKEN_FILE = Path(os.environ.get("FATSECRET_TOKEN_FILE") or Path.home() / ".fatsecret-mcp" / "token.json")
MEALS = ("breakfast", "lunch", "dinner", "other")

INSTRUCTIONS = (
    "Search food names in English. Look up any weight, volume or count you are unsure of before logging, "
    "and tell the user what you assumed. After logging, call get_diary and check each entry's calories "
    "against the serving's calories times the quantity. If a skill named fatsecret-diary is available, "
    "invoke it first."
)

mcp = MCPServer("fatsecret", instructions=INSTRUCTIONS)


def _enc(s):
    return up.quote(str(s), safe="")


def sign(http, url, params, consumer_secret, token_secret=""):
    """OAuth 1.0 HMAC-SHA1 signature (RFC 5849)."""
    pairs = sorted((_enc(k), _enc(v)) for k, v in params.items())
    norm = "&".join(f"{k}={v}" for k, v in pairs)
    base = "&".join([http.upper(), _enc(url), _enc(norm)])
    key = f"{_enc(consumer_secret)}&{_enc(token_secret)}".encode()
    return base64.b64encode(hmac.new(key, base.encode(), hashlib.sha1).digest()).decode()


def _creds():
    try:
        return os.environ["FATSECRET_CONSUMER_KEY"], os.environ["FATSECRET_CONSUMER_SECRET"]
    except KeyError:
        raise ToolError("Set FATSECRET_CONSUMER_KEY and FATSECRET_CONSUMER_SECRET") from None


def _user():
    try:
        t = json.loads(TOKEN_FILE.read_text())
        return t["token"], t["secret"]
    except FileNotFoundError:
        raise ToolError("Not authorized yet: run `fatsecret-mcp auth` once") from None


def _request(http, url, params, token=None, secret="", verifier=None, callback=None):
    key, cs = _creds()
    p = {
        **params,
        "oauth_consumer_key": key,
        "oauth_nonce": secrets.token_hex(16),
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": int(time.time()),
        "oauth_version": "1.0",
    }
    for k, v in (("oauth_token", token), ("oauth_verifier", verifier), ("oauth_callback", callback)):
        if v:
            p[k] = v
    p["oauth_signature"] = sign(http, url, p, cs, secret)
    q = up.urlencode(p, quote_via=up.quote)
    if http == "POST":  # FatSecret reads signed params from the body on POST, from the query on GET
        req = ur.Request(url, data=q.encode(), method=http, headers={"Content-Type": "application/x-www-form-urlencoded"})
    else:
        req = ur.Request(f"{url}?{q}", method=http)
    try:
        with ur.urlopen(req, timeout=30) as r:
            return r.read().decode()
    except urllib.error.HTTPError as e:
        raise ToolError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}") from None
    except urllib.error.URLError as e:
        raise ToolError(f"Network error: {e.reason}") from None


def _api(method, user=False, **params):
    token, secret = _user() if user else (None, "")
    data = json.loads(_request("GET", API, {"method": method, "format": "json", **params}, token, secret))
    if "error" in data:
        e = data["error"]
        raise ToolError(f"FatSecret error {e.get('code')}: {e.get('message')}")
    return data


def _list(x):
    """FatSecret returns a bare object instead of a list when there is one item."""
    return [] if x is None else x if isinstance(x, list) else [x]


def _date(iso):
    d = dt.date.fromisoformat(iso) if iso else dt.date.today()
    return d, (d - dt.date(1970, 1, 1)).days


def _form(text):
    d = {k: v[0] for k, v in up.parse_qs(text).items()}
    if "oauth_token" not in d:
        raise ToolError(f"Authorization failed: {text[:300]}")
    return d


def auth():
    """One-time three-legged OAuth: stores the user token in TOKEN_FILE."""
    rt = _form(_request("POST", f"{AUTH}/request_token", {}, callback="oob"))
    print(f"Open this URL, sign in and allow access:\n{AUTH}/authorize?oauth_token={rt['oauth_token']}")
    verifier = input("Verification code: ").strip()
    at = _form(_request("GET", f"{AUTH}/access_token", {}, rt["oauth_token"], rt["oauth_token_secret"], verifier))
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(json.dumps({"token": at["oauth_token"], "secret": at["oauth_token_secret"]}))
    try:
        TOKEN_FILE.chmod(0o600)
    except OSError:
        pass
    print(f"Saved to {TOKEN_FILE}")


@mcp.tool()
def search_foods(query: str, max_results: int = 10) -> list[dict]:
    """Search the FatSecret food database. Returns food_id, name, brand and a nutrition summary. Next step: get_servings(food_id)."""
    d = _api("foods.search", search_expression=query, max_results=min(max_results, 50))
    return [
        {"food_id": f["food_id"], "name": f["food_name"], "brand": f.get("brand_name"), "summary": f["food_description"]}
        for f in _list((d.get("foods") or {}).get("food"))
    ]


@mcp.tool()
def get_servings(food_id: str) -> list[dict]:
    """List the servings of a food. Each has a serving_id and `per`, the quantity its nutrition refers to
    (for example '100 g' or '1 medium'). Then call log_food."""
    d = _api("food.get.v4", food_id=food_id)
    return [
        {
            "serving_id": s["serving_id"],
            "per": f"{float(s['number_of_units']):g} {s['measurement_description']}",
            "serving": s["serving_description"],
            "metric": f"{s.get('metric_serving_amount', '?')} {s.get('metric_serving_unit', '')}".strip(),
            "calories": s["calories"],
            "protein_g": s["protein"],
            "carbs_g": s["carbohydrate"],
            "fat_g": s["fat"],
        }
        for s in _list(d["food"]["servings"]["serving"])
    ]


@mcp.tool()
def log_food(food_id: str, serving_id: str, name: str, units: float = 1, meal: str = "other", date: str = "") -> dict:
    """Add an entry to the diary. units is the quantity in the unit of the serving's `per` from get_servings:
    serving per='100 g' with units=150 logs 150 g; per='1 medium' with units=2 logs 2 medium.
    meal: breakfast, lunch, dinner or other. date: YYYY-MM-DD, default today. Afterwards call get_diary to report the day total."""
    meal = meal.lower()
    if meal not in MEALS:
        raise ToolError(f"meal must be one of {MEALS}")
    day, days = _date(date)
    d = _api(
        "food_entry.create", user=True, food_id=food_id, serving_id=serving_id,
        food_entry_name=name, number_of_units=units, meal=meal, date=days,
    )
    return {"food_entry_id": d["food_entry_id"]["value"], "date": day.isoformat()}


@mcp.tool()
def get_diary(date: str = "") -> dict:
    """Entries and totals (calories, protein, carbs, fat) for a day. date: YYYY-MM-DD, default today."""
    day, days = _date(date)
    es = _list((_api("food_entries.get.v2", user=True, date=days).get("food_entries") or {}).get("food_entry"))
    tot = lambda k: round(sum(float(e[k]) for e in es), 1)
    return {
        "date": day.isoformat(),
        "totals": {"calories": tot("calories"), "protein_g": tot("protein"), "carbs_g": tot("carbohydrate"), "fat_g": tot("fat")},
        "entries": [
            {
                "food_entry_id": e["food_entry_id"], "meal": e["meal"], "name": e["food_entry_name"],
                "description": e["food_entry_description"], "calories": e["calories"],
            }
            for e in es
        ],
    }


@mcp.tool()
def delete_entry(food_entry_id: str) -> dict:
    """Delete a diary entry by the food_entry_id shown by get_diary or log_food."""
    _api("food_entry.delete", user=True, food_entry_id=food_entry_id)
    return {"deleted": food_entry_id}


def main():
    if sys.argv[1:] == ["auth"]:
        auth()
    else:
        mcp.run()


if __name__ == "__main__":
    main()
