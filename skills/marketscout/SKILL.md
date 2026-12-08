---
name: marketscout
description: Find the best place to buy a specific product — new, refurbished or second-hand — across marketplaces in the user's region and abroad, comparing landed cost (price + shipping + import VAT/duty/fees), warranty, returns, seller trust and condition. Use when the user wants to buy something and asks where, for how much, whether a listing is a good deal, or to compare offers, including buying from the US/UK/Canada.
---

# Buying with marketscout

You have the `marketscout` CLI (or the MCP tools `search_listings`, `listing_details`, `landed_cost`,
`list_sources`). Prices it reports as `landed.total` are delivered to the user's door in their
currency; `landed.estimated: true` means part of the figure is a guess.

## 1. Pin down the target
Model, size/variant, connectivity, condition acceptable, budget, deadline, and what matters
(warranty, returns, pickup vs shipping). Ask only if the answer changes the search; otherwise assume
and say so. Check `marketscout sources` once to see which sources have keys.

## 2. Search wide, in each site's language
- One search per language family: Spanish for ES, German for DE/AT, French for FR/BE, Italian for IT,
  Dutch for NL, English for GB/US/CA. Use the terms sellers use ("46mm GPS", "Akku", "batería").
- Exclude noise with `--exclude` (bands, straps, cases, screen protectors, chargers, empty boxes,
  parts, "for parts", iCloud-locked): e.g. `--exclude "strap|band|armband|correa|funda|hülle|caja|box|parts|ersatzteil|icloud"`.
- New-price anchor first: `--condition new` (Amazon / Google Shopping / eBay new) so you know what a
  good second-hand price is.
- Consider far markets (`--far`) for expensive items: laptops, phones, cameras. Mention the trade-offs
  below before recommending one.
- Run `--json` and keep the refs.

## 3. Shortlist and read the listings
Take the 10–15 best by landed total within budget, mixing sources. For each run
`marketscout details <ref>` and extract, quoting the seller's words:
- battery health % (phones, watches, laptops), cycle count;
- warranty: manufacturer warranty end date, AppleCare, shop warranty length, receipt/invoice available;
- returns (days), seller type and feedback, location;
- defects, scratches, missing accessories, region/variant (keyboard layout, model number);
- red flags: account/iCloud lock, "no invoice", brand-new seller with high-value item, price far
  below the rest, payment or contact outside the platform.

## 4. Rank and recommend
Rank by value, not price alone: landed total first, then warranty and returns (a shop warranty or
30-day returns is worth real money on used electronics), then seller trust and condition. Give:
- a short table: landed total, condition, warranty/returns, seller, origin, link;
- one recommendation and one cheaper/riskier alternative, with the reason;
- questions to ask the seller, written in the seller's language.

## Buying abroad: say these out loud
- Imports outside the customs union pay VAT on price + shipping (+ duty), plus a courier clearance
  fee; marketscout estimates it unless eBay quotes its own import charges.
- Manufacturer warranty may not be honoured in the user's country (Apple: iPhone/iPad service can be
  limited to the country of purchase; Mac warranty is international).
- Region variants: US iPhones are eSIM-only; US/UK laptops have other keyboard layouts and plugs;
  check bands/frequencies for phones.
- Returns from abroad are slow and expensive; factor that into "value".
- EU distance-selling law: a business seller in the EU owes a consumer 14 days to withdraw even if the
  listing says "no returns" (eBay often reports returnsAccepted=false for cross-border buyers). Private
  sellers owe nothing beyond "as described" (platform buyer protection).
- Aggregators (Google Shopping) also list marketplace offers (Wallapop, eBay…); treat them as the
  marketplace's listing, not a shop, and deduplicate against direct results.
- If a new item costs little more than used (a new-price anchor within ~10–15 %), recommend new:
  full warranty and returns usually outweigh the saving.

Never buy, message sellers or enter payment details yourself; hand the user links and drafted
messages.
