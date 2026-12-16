# Backlog

Measured on 16-Dec-2026 with a real MCP client (mcp 2.3.0, protocol 2025-11-25): one
`search_listings` call (40 results, ES + DE) returned about 56k characters (roughly 14k tokens),
28 fields per result, about 10 of them empty. No tool declares annotations; only `list_sources`
has an output schema; the server reports an empty version.

1. **Compact search results for agents.** Drop empty fields, images and fields already in `ref`;
   trim aggregator offers; lower the default `top`. Full listings stay in `listing_details`.
   Measure characters per call before and after. *(done on branch `compact-results`, same query:
   40 results 55.9k -> 33.9k characters (-39 %); new default of 20 results 17.3k (-69 %); fields per
   result 28 -> ~15. The MCP SDK pretty-prints JSON with indent 2: minified, the 20 results would be
   13.0k. Revisit with item 3.)*
2. **Tool annotations and server metadata.** All tools are read-only and query external APIs:
   declare `readOnlyHint`, `openWorldHint` and a title per tool; set the server version from the
   package. *(done on branch `compact-results`: annotations, titles, server version, title and
   instructions; `destructiveHint`/`idempotentHint` left out on purpose, the spec makes them
   meaningful only for tools that write. Contract test in tests/test_mcp.py, checked on SDK 1.x
   and 2.x.)*
3. **Typed tool results (output schemas).** Return typed models so every tool publishes an
   output schema: a contract clients can validate. Check what clients receive when both
   `structuredContent` and the text copy are sent (size doubles for clients that keep both).
   *(done on branch `compact-results`: `marketscout/schemas.py`, all 6 tools publish an output
   schema on SDK 1.x and 2.x; structured result equals the text copy, no nulls added; tests check
   that summary() and to_dict() match the schemas key for key; CI runs the contract tests.)*
4. **Provider usage and cost metering.** Record per call: provider requests, latency per
   provider, errors, results returned. Show the remaining SerpApi quota in `list_sources`
   (its account endpoint does not count against the quota). Cache identical searches for a few
   minutes: agents repeat searches far more often than people do, and paid calls add up.
5. **eBay `listing_details` marketplace.** Refs from a search carry no marketplace, so details
   are always requested through EBAY_ES. Put the marketplace in the ref.

6. **Placeholder prices.** Second-hand listings priced at 1 EUR (a common "make an offer" bait)
   sort to the top by landed cost. Flag prices far below the median of the same search as
   `suspect_price` instead of ranking them first.

Not planned: a remote HTTP transport. The server calls providers with the user's own keys;
exposing it over HTTP needs delegated auth (OAuth with per-client scopes) first.
