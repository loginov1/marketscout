---
name: marketscout
description: Find the best and most convenient way to buy something — one product or a shopping list, new, refurbished or second-hand — across shops and marketplaces in the user's country and abroad, comparing landed cost (price + shipping + import VAT/duty/fees), number of shops and parcels, warranty, returns, seller trust and condition. Use when the user wants to buy something and asks where, for how much, whether a listing is a good deal, to compare offers, to buy several items (spare parts, bulbs, consumables) in as few orders as possible, or to buy from the US/UK/Canada.
---

# Buying with marketscout

You have the `marketscout` CLI (or the MCP tools `search_listings`, `plan_basket`, `listing_details`,
`landed_cost`, `list_sources`, `user_preferences`). Prices reported as `landed.total` are delivered
to the user's door in their currency; `estimated: true` means part of the figure is a guess.

The goal is the **best overall deal for this situation**, not the lowest number: price, shipping
paid once rather than several times, fewer parcels and returns to deal with, quality and the user's
own priorities.

## 0. Know the user's priorities
Call `user_preferences` (or read `[preferences] notes` from `marketscout config show`) once. Apply
those notes to what you recommend (materials, technology, brands), not only to how you sort: e.g.
"health first" means flicker-free halogen over a cheap LED, steel over non-stick, glass or steel
over plastic, even when it costs a little more or uses more energy. Say when a priority changed the
recommendation.

## 1. Pin down the target
Model, size/variant, connectivity, condition acceptable, quantity, budget, deadline, and what matters
(warranty, returns, pickup vs shipping). Ask only if the answer changes the search; otherwise assume
and say so. Check `marketscout sources` once to see which sources have keys.

For consumables and spare parts identify the **exact code** first (socket G4/G9/E27/GX5.3, voltage,
watts, model or part number, pack size) from the user's photo or words. Mains vs low voltage, base
and size decide compatibility; a wrong one can be dangerous (a 12 V lamp on 230 V bursts).

## 2a. One product: search wide, in each site's language
- One search per language family: Spanish for ES, German for DE/AT, French for FR/BE, Italian for IT,
  Dutch for NL, English for GB/US/CA. Use the terms sellers use ("46mm GPS", "Akku", "batería").
- Always filter: `--include` with the code that must appear (`--include "G4"`), `--exclude` noise
  (bands, cases, parts, "for parts", iCloud-locked, LED when you want halogen…). Aggregators return
  plenty of unrelated items without it.
- New-price anchor first: `--condition new` (Amazon / Google Shopping / eBay new) so you know what a
  good second-hand price is.
- Consider far markets (`--far`) for expensive items: laptops, phones, cameras. Mention the trade-offs
  below before recommending one.
- Run `--json` and keep the refs.

## 2b. Several items: plan the basket, don't price items one by one
When the user needs more than one thing, especially cheap ones, shipping and the number of orders
matter more than the unit price. Use `marketscout basket` / `plan_basket`:

```
marketscout basket "4 x bombilla halógena G4 12V 10W | +G4 | +10 ?W | -LED" \
                   "2 x bombilla incandescente standard mate E27 40W | +E-?27 | +\b40 ?W | -LED|horno"
```
- `N x` quantity; `| +REGEX` must match (several `+` all must match); `| -REGEX` drops a title.
- It searches each item, groups offers by shop, pays shipping once per shop, respects pack sizes,
  and ranks plans: **one more shop must save more than `extra_store_penalty` (default 5) to win**.
  It also shows the lowest-total plan so the user can see what convenience costs.
- If an item comes back empty, rephrase the query the way shops title it (shape, finish, brand) —
  e.g. "incandescente standard mate E27 40W" instead of "incandescente E27 40W".
- Aggregators miss many **specialist shops** (electrical, hardware, pharmacy, bike, photo…). Always
  run one or two web searches for a domestic specialist that sells the whole list (e.g. "tienda
  material eléctrico online bombillas G4 G9 E27"), open its pages, and compare its total (items +
  its shipping, free-shipping threshold) with the best plan. A single specialist that has everything
  often beats two marketplace sellers.
- Then decide like a person would: one shop if the extra cost is small; split only when it saves
  real money or one shop lacks an item; mention free-shipping thresholds that a small top-up would
  reach; prefer a shop the user can pick up from if it's nearby.

## 3. Shortlist and read the listings
Take the 10–15 best by landed total within budget, mixing sources. For each run
`marketscout details <ref>` and extract, quoting the seller's words:
- battery health % (phones, watches, laptops), cycle count;
- warranty: manufacturer warranty end date, AppleCare, shop warranty length, receipt/invoice available;
- returns (days), seller type and feedback, location;
- defects, scratches, missing accessories, region/variant (keyboard layout, model number);
- red flags: account/iCloud lock, "no invoice", brand-new seller with high-value item, price far
  below the rest, payment or contact outside the platform.
Before recommending a shop you have not used in this conversation, open its product page and confirm
stock, price and shipping (and the free-shipping threshold).

## 4. Rank and recommend
Rank by value, not price alone: landed total first, then warranty and returns (a shop warranty or
30-day returns is worth real money on used electronics), then seller trust and condition, then the
user's priorities. Give:
- a short table: landed total, condition, warranty/returns, seller or shop, origin, link;
- for a basket: the plan (shop → items → subtotal, shipping, total) and why it beats the cheapest
  split or the single-shop option;
- one recommendation and one cheaper/riskier alternative, with the reason;
- questions to ask the seller, written in the seller's language.

## Links
Give only links that open for the user: the shop's or marketplace's own page. **Never** hand out
`google.com/search?ibp=oshop…` links — they show "no details available" outside the Google session
that produced them. Google Shopping results carry `url_is_google: true` until resolved; resolve them
with `marketscout details <ref>`, `search --direct N`, or let `basket` do it (each resolution costs
one SerpApi search; the free plan has 250 a month).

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
