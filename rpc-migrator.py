#!/usr/bin/env python3
"""rpc-migrator.py — find hardcoded RPC endpoint URLs in a tree and,
only with --apply, replace them with environment-variable references.

THE SAFETY CONTRACT: this tool never prints a full key-bearing URL.
Reports show file:line and the URL's HOST ONLY — no scheme, no path,
no query, no key. A migration tool that leaks the key it exists to
rotate would be worse than the problem.

Detection: a URL is an RPC endpoint hit when its host
  - is listed in the config's host map, or
  - matches a built-in provider/public-endpoint host suffix
    (public chain endpoints and the usual key-bearing providers), or
  - contains "rpc" in the host name.

Replacement: the URL is replaced by ${ENV_NAME}, where ENV_NAME comes
from the config's host map when the host is listed there, else from
host keywords (base/polygon/...), else the configured default.
URLs already inside a ${...} reference, and files with binary or
unreadable content, are skipped. Dry-run is the default; --apply is
the only mode that writes.

Usage:
  python3 rpc-migrator.py PATH [--config migrator.json]
  python3 rpc-migrator.py PATH --apply [--config migrator.json]
"""

import argparse
import json
import os
import re
import sys
from urllib.parse import urlparse

URL_RE = re.compile(r"https?://[^\s\"'\)\],;<>]+")

# Host suffixes treated as RPC endpoints without any config.
KNOWN_HOST_SUFFIXES = (
    "mainnet.base.org", "base.org", "publicnode.com", "drpc.org",
    "alchemy.com", "infura.io", "ankr.com", "quicknode.com",
    "chainstack.com", "blastapi.io", "1rpc.io", "llamarpc.com",
    "polygon-rpc.com", "polygon.technology", "flare.network",
    "binance.org", "avax.network", "arbitrum.io", "optimism.io",
    "rpc.ankr.com", "blockpi.network", "tenderly.co", "moralis.io",
    "getblock.io", "nodereal.io", "pocket.network", "onfinality.io",
)

# Host keyword -> env var name, used when the host is not in the
# config's explicit map.
KEYWORD_ENV = (
    ("base", "BASE_RPC_URL"),
    ("polygon", "POLYGON_RPC_URL"),
    ("matic", "POLYGON_RPC_URL"),
    ("flare", "FLARE_RPC_URL"),
    ("solana", "SOLANA_RPC_URL"),
    ("arbitrum", "ARBITRUM_RPC_URL"),
    ("optimism", "OPTIMISM_RPC_URL"),
    ("avalanche", "AVALANCHE_RPC_URL"),
    ("avax", "AVALANCHE_RPC_URL"),
    ("bsc", "BSC_RPC_URL"),
    ("binance", "BSC_RPC_URL"),
    ("ethereum", "ETHEREUM_RPC_URL"),
    ("mainnet", "ETHEREUM_RPC_URL"),
)

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}


def host_of(url):
    try:
        return (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def is_rpc_host(host, config):
    if not host:
        return False
    if host in config.get("hosts", {}):
        return True
    if "rpc" in host:
        return True
    return any(host == s or host.endswith("." + s) or host.endswith(s)
               for s in KNOWN_HOST_SUFFIXES)


def env_name_for(host, config):
    hosts = config.get("hosts", {})
    if host in hosts:
        return hosts[host]
    for keyword, env_name in KEYWORD_ENV:
        if keyword in host:
            return env_name
    return config.get("default_env", "RPC_URL")


def inside_env_ref(line, start):
    """True if the match at `start` sits inside a ${...} reference."""
    open_idx = line.rfind("${", 0, start)
    if open_idx == -1:
        return False
    close_idx = line.find("}", open_idx)
    return close_idx == -1 or close_idx > start


def scan_file(path, config):
    """Return [(lineno, host, env_name, start, end, url_len)] for hits.

    The URL itself is deliberately NOT part of the result: callers get
    the host and the span, never the key-bearing string.
    """
    try:
        with open(path, "r", encoding="utf-8", errors="strict") as fh:
            lines = fh.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    hits = []
    for lineno, line in enumerate(lines, 1):
        for m in URL_RE.finditer(line):
            if inside_env_ref(line, m.start()):
                continue
            host = host_of(m.group(0))
            if is_rpc_host(host, config):
                hits.append((lineno, host, env_name_for(host, config),
                             m.start(), m.end(), len(m.group(0))))
    return hits


def apply_file(path, config):
    """Replace hits in `path`; returns the number of replacements."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError):
        return 0
    count = 0

    def repl(m):
        nonlocal count
        host = host_of(m.group(0))
        if not is_rpc_host(host, config):
            return m.group(0)
        count += 1
        return "${%s}" % env_name_for(host, config)

    # ${...} spans are protected: rebuild line by line, skipping any
    # match that begins inside an existing reference.
    out_lines = []
    for line in text.splitlines(keepends=True):
        spans, last, buf = [], 0, ""
        for m in URL_RE.finditer(line):
            if inside_env_ref(line, m.start()):
                continue
            spans.append(m)
        for m in spans:
            buf += line[last:m.start()] + repl(m)
            last = m.end()
        buf += line[last:]
        out_lines.append(buf)
    if count:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("".join(out_lines))
    return count


def iter_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in sorted(filenames):
            yield os.path.join(dirpath, name)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Scan a tree for hardcoded RPC endpoints "
                    "(host-only report) and optionally migrate them "
                    "to env-var references.")
    parser.add_argument("path", help="file or directory to scan")
    parser.add_argument("--config", help="JSON config: "
                        '{"hosts": {"host": "ENV_NAME"}, '
                        '"default_env": "RPC_URL"}')
    parser.add_argument("--apply", action="store_true",
                        help="rewrite files (default is dry-run report)")
    args = parser.parse_args(argv)

    config = {}
    if args.config:
        with open(args.config, "r", encoding="utf-8") as fh:
            config = json.load(fh)

    files = [args.path] if os.path.isfile(args.path) \
        else list(iter_files(args.path))
    total_hits = 0
    total_changed = 0
    for path in files:
        hits = scan_file(path, config)
        for lineno, host, env_name, _s, _e, _n in hits:
            total_hits += 1
            print("%s:%d host=%s -> ${%s}" % (path, lineno, host, env_name))
        if args.apply and hits:
            total_changed += apply_file(path, config)
    mode = "apply" if args.apply else "dry-run"
    print("rpc-migrator: %d hit(s) in %s mode, %d replacement(s)"
          % (total_hits, mode, total_changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
