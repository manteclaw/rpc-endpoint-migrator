# rpc-endpoint-migrator

Stop hand-editing RPC URLs out of a codebase one file at a time.
Scan a tree for hardcoded chain RPC endpoints — public endpoints and
key-bearing provider URLs — report every hit as **file:line with the
host only**, and, only with `--apply`, replace each hit with an
env-var reference like `${BASE_RPC_URL}`. Dry-run by default.

```bash
# Report (changes nothing):
python3 rpc-migrator.py ~/scripts
# /home/you/scripts/fees.py:3 host=mainnet.base.org -> ${BASE_RPC_URL}
# /home/you/scripts/swap.py:7 host=base-mainnet.g.alchemy.com -> ${BASE_RPC_URL}
# rpc-migrator: 2 hit(s) in dry-run mode, 0 replacement(s)

# Migrate:
python3 rpc-migrator.py ~/scripts --apply
# RPC = "https://mainnet.base.org"            ->  RPC = "${BASE_RPC_URL}"
# RPC = "https://...alchemy.com/v2/<KEY>"     ->  RPC = "${BASE_RPC_URL}"
```

## The safety contract

A migration tool that prints the key it exists to rotate would be
worse than the problem. So:

- **Reports contain hosts only.** No scheme, no path, no query, no
  key — ever, in any mode. The full URL is used internally to compute
  the replacement span and is then discarded.
- The test suite enforces this: a fixture key-bearing URL's key is
  asserted absent from stdout, stderr, *and* the migrated file.

## How hits are decided

A URL is an RPC hit when its host is in the config's explicit host
map, matches a built-in list of public-endpoint/provider host
suffixes, or contains `rpc` in the host name. The env name comes
from, in order: the config host map, a host-keyword table
(`base` → `BASE_RPC_URL`, `polygon` → `POLYGON_RPC_URL`, `flare` →
`FLARE_RPC_URL`, ...), or the configured default (`RPC_URL`).

```json
{
  "hosts": {"rpc.example-provider.com": "EXAMPLE_RPC_URL"},
  "default_env": "RPC_URL"
}
```

Already-migrated `${...}` references are skipped, and a second
`--apply` run is a no-op — the tool is idempotent, so it is safe to
wire into a pre-commit sanity pass. Binary and non-UTF-8 files are
skipped silently. `.git`, `node_modules` and virtualenv directories
are not descended into.

## Honest limits

- Detection is host-based heuristics, not semantic analysis: an RPC
  endpoint on a bare IP or an unlisted host with no `rpc` in the name
  will be missed unless you add it to the config host map. The dry-run
  report is the review step — read it before `--apply`.
- The replacement is the literal text `${ENV_NAME}`. If your files
  are Python and you want `os.environ["ENV_NAME"]` expressions
  instead, that is a deliberate non-goal: the `${...}` form is
  language-neutral, greppable, and makes the follow-up pass (wiring
  each file's config loader) easy to find. Files that already read
  the variable from the environment are untouched.
- Non-RPC URLs (docs links, explorer links) are not hits and are
  never rewritten.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Fixture-tree tests cover: a public URL migrated, a key-bearing URL
reported host-only and migrated with the key appearing nowhere, an
existing `${...}` reference left untouched, a non-RPC URL ignored,
dry-run changing nothing, `--apply` idempotence, and the config host
map taking precedence over keyword guessing.

## Why this exists

"Parameterise the hardcoded RPC endpoint" was the single most
repeated clean-up note across a month of preparing scripts for
publication — every codebase that grows organically pastes the same
provider URL into a dozen files, and then one endpoint change or one
leaked-key rotation becomes an afternoon of grep-and-pray. This does
that pass mechanically, with the one property a hand pass can't
guarantee: the key never gets printed along the way.

## License

MIT — see `LICENSE`.

---
<!-- manteclaw-funnel -->
**More from Manteclaw:** free MCP server with 100 tools (no API key) — add `https://manteclaw-mcp-lite.fly.dev/mcp` to your MCP client. Paid per-call x402 APIs (signed receipts, five chains): https://manteclaw-x402.fly.dev/ · Offline dev-tool bundles: [Ethereum Protocol Toolkit](https://payhip.com/b/K2cGD) and more at https://payhip.com/Manteclaw
