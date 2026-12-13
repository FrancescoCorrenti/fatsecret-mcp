<p align="center">
  <img src="logo.svg" width="120" alt="fatsecret-mcp logo">
</p>

<h1 align="center">fatsecret-mcp</h1>

<p align="center">
  Tell Claude what you ate. It looks the food up on FatSecret and writes it to your food diary.
</p>

> Unofficial. Not affiliated with or endorsed by FatSecret.

## What it does

Five tools, one file, no dependency besides the MCP SDK (OAuth 1.0 signing uses the standard library):

| Tool | Purpose |
| --- | --- |
| `search_foods` | Find a food, with a nutrition summary |
| `get_servings` | List the servings of a food and the nutrition of one serving |
| `log_food` | Add an entry to the diary (meal, date, number of servings) |
| `get_diary` | Entries and totals (calories, protein, carbs, fat) for a day |
| `delete_entry` | Remove an entry |

You say "150 g of cooked pasta for lunch". Claude searches, picks a serving, logs it, and reads the day total back.

## Setup

**1. Get API keys.** Create an app at [platform.fatsecret.com](https://platform.fatsecret.com) and copy the **OAuth 1.0 Consumer Key and Consumer Secret**. The OAuth 2.0 Client Secret shown next to them is a different value and will not work here (calls fail with "Invalid signature").

**2. Authorize your account (once).** Set the two variables, then run the auth command and follow the prompts. It prints a URL; sign in to FatSecret, allow access, and paste the verification code back. The sign-in page only takes an email and a password: if you normally use Google or another social login, first set a password with "Forgot password".

```
FATSECRET_CONSUMER_KEY=...
FATSECRET_CONSUMER_SECRET=...

uvx --from git+https://github.com/FrancescoCorrenti/fatsecret-mcp fatsecret-mcp auth
```

The user token is stored in `~/.fatsecret-mcp/token.json` (override with `FATSECRET_TOKEN_FILE`). Keep it private.

**3. Add the server to your MCP client.**

Claude Code:

```
claude mcp add fatsecret -e FATSECRET_CONSUMER_KEY=... -e FATSECRET_CONSUMER_SECRET=... -- uvx --from git+https://github.com/FrancescoCorrenti/fatsecret-mcp fatsecret-mcp
```

Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "fatsecret": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/FrancescoCorrenti/fatsecret-mcp", "fatsecret-mcp"],
      "env": {
        "FATSECRET_CONSUMER_KEY": "...",
        "FATSECRET_CONSUMER_SECRET": "..."
      }
    }
  }
}
```

## Notes

- **API edition.** FatSecret does not document which methods each edition includes. Searching and writing to the diary worked with a newly registered app; if a call fails with an authorization error, check what your edition allows.
- **IP restrictions.** FatSecret can reject calls from addresses that are not in the allowed list of your app (error 21, "Invalid IP address detected"). Add your address in the FatSecret developer console.
- **Units.** `log_food` takes `units` in the unit of the serving's `per` field: a serving with `per` = "100 g" and `units` = 150 logs 150 g, a serving with `per` = "1 medium" and `units` = 2 logs 2 medium.
- **Regional products.** `search_foods` queries FatSecret's international database. Products that exist only in a regional one (for example Italian brands, visible on fatsecret.it) are not found, and the `region` search option is not available on every edition. `log_food` still accepts their ids: the food id is the `rid=` number and the serving id the `value` of the `portionid` option in the HTML of the regional product page. A serving id of `-1` means the page's base quantity (for example 100 g). Always read the day back with `get_diary` to check the scale.
- **Dates** are `YYYY-MM-DD` and default to today in the local time zone.

## Development

```
pip install -e .
python test_fatsecret_mcp.py
```

The tests are offline: the signature is checked against a published OAuth 1.0 example, and the tools run against a fake API.

## License

MIT
