# marketscout

Search marketplaces through their **official APIs** and compare listings by what they really cost
delivered to your door: price + shipping + import VAT, customs duty and clearance fees, converted to
your currency. For a shopping list it finds the most convenient way to buy everything: as few shops
as sensible, shipping paid once per shop, pack sizes respected. Comes with a CLI, an MCP server for
Claude and other MCP clients, and a Claude skill that reads listings (battery health, warranty,
returns, red flags) and ranks them.

```
$ marketscout search "apple watch series 11 46mm" --condition used --max 300 --exclude "strap|band|case"
  262.95 EUR  free              used  ES ebay       shop 98%  SMARTWATCH APPLE WATCH SERIES 11 46MM (GPS)…
~ 274.10 EUR  +15     +imp 0    used  DE ebay       priv 100% Apple Watch Series 11 46mm Aluminium…
```

## Sources

| Source | Markets | Needs |
|---|---|---|
| `ebay` — eBay Browse API | ES DE FR IT NL AT IE BE GB US CA CH PL AU | free eBay developer keys |
| `amazon` — Amazon results via SerpApi | ES DE FR IT NL GB US CA | SerpApi key (free tier 250/month) |
| `google_shopping` — Google Shopping via SerpApi | ES DE FR IT NL PT GB US CA | same SerpApi key |

Only documented, permitted APIs ship in this repository. You can add your own sources as plugins
(see [examples/plugins](examples/plugins/README.md)); you are responsible for respecting the terms of
the sites they use.

## Landed cost

For deliveries into an EU country:

- **from inside the EU**: price + shipping;
- **from outside the EU**: customs value = price + shipping; duty by category above 150 € (a flat
  3 € per item below, from July 2026); VAT of your country on value + duty; a clearance fee
  (configurable). eBay's own import charges replace the estimate when eBay quotes them.

Totals that contain a guess (unknown shipping, assumed duty, clearance fee) are marked `~`.
Duty rates are yours to set per category; most electronics are 0 %. Check
[TARIC](https://ec.europa.eu/taxation_customs/dds2/taric/) for anything else. Other destination
countries get price + shipping and a note.

## Install

As a Claude Code plugin (skill + MCP server; needs [uv](https://docs.astral.sh/uv/)):

```
/plugin marketplace add loginov1/marketscout
/plugin install marketscout@marketscout
```

As a command-line tool:

```
uv tool install 'marketscout[mcp,keyring] @ git+https://github.com/loginov1/marketscout'
marketscout config init                     # creates ~/.config/marketscout/config.toml
marketscout secrets set ebay_client_id      # prompts without echo; stored in your OS keyring
marketscout secrets set ebay_client_secret
marketscout secrets set serpapi_key         # optional: Amazon + Google Shopping
marketscout sources                         # what's ready
```

**eBay keys**: developer.ebay.com → Application Keysets → *Production*. Production keys stay
disabled until you apply for the Marketplace Account Deletion exemption ("I do not persist eBay
data"); activation can take a few hours.

## Use

```
marketscout search "macbook air m4 13" --condition new --far --category laptop --top 20
marketscout search "iphone 16 pro 256" --markets ES,DE --condition refurbished --json
marketscout details "ebay:v1|123456789|0"          # description, returns, import charges
marketscout landed 899 USD US --shipping 40 --category laptop
```

### Shopping lists

```
marketscout basket "4 x halogen bulb G4 12V 10W | +G4 | +10 ?W | -LED" \
                   "4 x halogen bulb G9 60W | +G9 | +60 ?W | -LED|oven" \
                   "2 x incandescent bulb standard frosted E27 40W | +E-?27 | +\b40 ?W | -LED"
```

```
[BEST] — EUR 17.46  (2 shops: items 8.56 + shipping 8.90)
      3.08  4 x halogen bulb G4 12V 10W  [Shop A] Halogen bi-pin G4 10 W 12 V x4
      3.52  4 x halogen bulb G9 60W      [Shop A] Halogen G9 60W x4
      1.08  2 x incandescent bulb E27 40W [Shop B] Standard Softone 40W E-27 x2
[cheapest] — …
```

Each item is searched (Google Shopping and Amazon by default), offers are grouped by shop, shipping
is counted once per shop, and plans are ranked so that **one more shop must save more than
`extra_store_penalty` (default 5) to win**; the lowest-total plan is shown too. Item syntax:
`N x query | +must-match regex | -drop regex` (a `|` inside a filter continues its regex). Unknown
shipping is assumed at `default_shipping` per shop and marked as an estimate. Aggregators don't
cover every shop: the Claude skill also checks domestic specialist shops on the web and compares.

### Direct links

Google Shopping result links only open inside a Google session. `marketscout details <ref>` and
`search --direct N` swap them for the shop's own page (SerpApi immersive product, one search each);
`basket` resolves the links of the plans it shows (`--direct 10` by default).

### Your priorities

`[preferences] notes` in your config are free-text priorities the Claude skill applies when choosing
(e.g. "health first: flicker-free lighting, no plastic in contact with food").

### With Claude

```
claude mcp add marketscout -- marketscout mcp
# tools: search_listings, plan_basket, listing_details, landed_cost, list_sources, user_preferences
```

Every tool is read-only (nothing is bought or reserved) and says so in its MCP annotations; every
tool publishes an output schema (`marketscout/schemas.py`). Search results are compact for the
model's context: an absent field is unknown or empty, and `listing_details` returns the full
listing.

Copy or symlink `skills/marketscout` into your skills folder (`~/.claude/skills/`) so Claude follows
the shortlist → read listings → rank workflow, including the caveats of buying abroad (regional
warranty, eSIM-only US phones, keyboard layouts).

## Privacy

Your location, postal code and keys live in your config and keyring, never in the repository.
The pre-commit guard blocks e-mails, phone numbers, IBANs, card numbers, precise coordinates,
document files and anything in your private denylist:

```
git config core.hooksPath .githooks
git config marketscout.denylist ~/somewhere/outside/denylist.txt
```

## Development

```
python -m unittest discover -s tests -t .
```

Standard library only for the core; `mcp` and `keyring` are optional extras. With the `mcp` extra
installed, `tests/test_mcp.py` also checks the tool contract (annotations, output schemas, and that
the results match them); CI runs it in a separate step.

## License

MIT
