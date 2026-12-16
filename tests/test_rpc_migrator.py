#!/usr/bin/env python3
"""Tests for rpc-migrator.py on a fixture tree.

Headline contract, enforced here: a key-bearing provider URL is
reported HOST ONLY and migrated WITHOUT the key ever appearing in
any output — stdout, stderr, or the migrated file.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "rpc-migrator.py"

API_KEY = "TESTKEY-abcdef0123456789abcdef0123456789"
PUBLIC_URL = "https://mainnet.base.org"
KEY_URL = "https://base-mainnet.g.alchemy.com/v2/" + API_KEY


def make_tree(d):
    root = Path(d)
    (root / "public.py").write_text(
        'RPC = "%s"\nprint(RPC)\n' % PUBLIC_URL)
    (root / "keyed.py").write_text(
        'RPC = "%s"\n' % KEY_URL)
    (root / "already.py").write_text(
        'import os\nRPC = os.environ.get("BASE_RPC_URL", "${BASE_RPC_URL}")\n')
    (root / "plain.txt").write_text(
        "docs live at https://example.com/some/page\n")
    return root


def run_tool(*argv):
    return subprocess.run([sys.executable, str(TOOL), *argv],
                          capture_output=True, text=True)


class ReportTests(unittest.TestCase):
    def test_report_is_host_only_and_key_never_printed(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_tree(d)
            proc = run_tool(str(root))
            self.assertEqual(proc.returncode, 0)
            out = proc.stdout + proc.stderr
            self.assertIn("mainnet.base.org", out)
            self.assertIn("base-mainnet.g.alchemy.com", out)
            self.assertNotIn(API_KEY, out)
            self.assertNotIn(KEY_URL, out)
            self.assertNotIn("/v2/", out)

    def test_dry_run_changes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_tree(d)
            before = (root / "keyed.py").read_text()
            proc = run_tool(str(root))
            self.assertIn("dry-run", proc.stdout)
            self.assertEqual((root / "keyed.py").read_text(), before)

    def test_non_rpc_urls_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_tree(d)
            proc = run_tool(str(root))
            self.assertNotIn("example.com", proc.stdout)


class ApplyTests(unittest.TestCase):
    def test_apply_migrates_public_and_keyed_urls(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_tree(d)
            proc = run_tool(str(root), "--apply")
            self.assertEqual(proc.returncode, 0)
            self.assertNotIn(API_KEY, proc.stdout + proc.stderr)
            self.assertEqual((root / "public.py").read_text(),
                             'RPC = "${BASE_RPC_URL}"\nprint(RPC)\n')
            keyed = (root / "keyed.py").read_text()
            self.assertEqual(keyed, 'RPC = "${BASE_RPC_URL}"\n')
            self.assertNotIn(API_KEY, keyed)

    def test_apply_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_tree(d)
            run_tool(str(root), "--apply")
            snapshot = {p.name: p.read_text()
                        for p in root.iterdir() if p.is_file()}
            proc = run_tool(str(root), "--apply")
            self.assertIn("0 hit(s)", proc.stdout)
            for name, content in snapshot.items():
                self.assertEqual((root / name).read_text(), content)

    def test_existing_env_references_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_tree(d)
            before = (root / "already.py").read_text()
            run_tool(str(root), "--apply")
            self.assertEqual((root / "already.py").read_text(), before)

    def test_config_host_map_wins(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "a.py").write_text(
                'RPC = "https://rpc.example-provider.com"\n')
            cfg = Path(d) / "cfg.json"
            cfg.write_text('{"hosts": {"rpc.example-provider.com": '
                           '"EXAMPLE_RPC_URL"}}')
            proc = run_tool(str(root), "--apply", "--config", str(cfg))
            self.assertEqual(proc.returncode, 0)
            self.assertEqual((root / "a.py").read_text(),
                             'RPC = "${EXAMPLE_RPC_URL}"\n')


if __name__ == "__main__":
    unittest.main()
