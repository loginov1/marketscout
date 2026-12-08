# marketscout

Search marketplaces through their **official APIs** and compare listings by what they really cost
delivered to your door: price + shipping + import VAT, customs duty and clearance fees, converted to
your currency. Comes with a CLI, an MCP server for Claude and other MCP clients, and a Claude skill
that reads listings (battery health, warranty, returns, red flags) and ranks them.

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

### With Claude

```
claude mcp add marketscout -- marketscout mcp     # tools: search_listings, listing_details, landed_cost, list_sources
```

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

Standard library only for the core; `mcp` and `keyring` are optional extras.

## License

MIT
