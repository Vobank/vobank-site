"""Tests for tools/redact.py. All names, paths and tokens here are made up."""

import importlib.util
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "redact.py"

spec = importlib.util.spec_from_file_location("redact", TOOL)
redact = importlib.util.module_from_spec(spec)
spec.loader.exec_module(redact)


def r(text, **kw):
    kw.setdefault("use_auto", False)
    out, _ = redact.redact_text(text, **kw)
    return out


def run_cli(*args, stdin=None):
    return subprocess.run(
        [sys.executable, str(TOOL), *args],
        input=stdin, capture_output=True, text=True, encoding="utf-8",
    )


class Paths(unittest.TestCase):
    def test_windows_home_path_and_name_elsewhere(self):
        out = r(r"opened C:\Users\jdoe\projects\app\main.py; jdoe said hi")
        self.assertEqual(out, "opened <path>; <user> said hi")

    def test_windows_path_with_spaces_in_folders(self):
        out = r(r"log at C:\Users\Jane Roe\My Documents\run.log done. Signed, Jane")
        self.assertNotIn("Jane", out)
        self.assertNotIn("Roe", out)
        self.assertNotIn("Documents", out)
        self.assertIn("<path> done.", out)

    def test_json_escaped_windows_path_keeps_json_valid(self):
        src = json.dumps({"cwd": "C:\\Users\\jdoe\\repo", "note": "ok"})
        out = r(src)
        self.assertEqual(json.loads(out), {"cwd": "<path>", "note": "ok"})

    def test_forward_slash_windows_path(self):
        self.assertEqual(r("C:/work/secret-client/notes.txt"), "<path>")

    def test_unc_path(self):
        self.assertEqual(r(r"copied to \\fileserver\share\team\a.txt"), "copied to <path>")

    def test_posix_paths(self):
        out = r("cd /home/jdoe/src && ls /Users/jdoe/Desktop and /var/log/app.log")
        self.assertEqual(out, "cd <path> && ls <path> and <path>")

    def test_file_url(self):
        self.assertEqual(r("see file:///C:/Users/jdoe/x.html"), "see <path>")

    def test_bare_scheme_and_dotted_file_names_kept(self):
        text = "browsers block `file://` pages; edit .claude/settings.local.json"
        self.assertEqual(r(text), text)

    def test_relative_and_tilde_paths_kept(self):
        text = "wrote .claude/autopilot/log.md and ~/.claude/autopilot.conf on branch autopilot/20260101-0900"
        self.assertEqual(r(text), text)

    def test_urls_and_slash_commands_kept(self):
        text = "see https://github.com/Vobank/fresh-web then run /plugin install fresh-web@vobank and /autopilot:status"
        self.assertEqual(r(text), text)


class NamesAndHosts(unittest.TestCase):
    def test_explicit_names_case_insensitive(self):
        self.assertEqual(r("Alex wrote it, alex@ is not email", names=["Alex"]), "<user> wrote it, <user>@ is not email")

    def test_name_inside_other_word_kept(self):
        self.assertEqual(r("Alexander and Alex", names=["Alex"]), "Alexander and <user>")

    def test_generic_names_not_learned(self):
        out = r(r"C:\Users\Public\x.txt and the public API")
        self.assertEqual(out, "<path> and the public API")

    def test_hosts(self):
        out = r("served at my-pc.tail1234.ts.net and printer.local; box DESK-42 up", hosts=["DESK-42"])
        self.assertEqual(out, "served at <host> and <host>; box <host> up")

    def test_auto_names_from_this_computer(self):
        users, _ = redact.auto_names()
        for name in users:
            out, _ = redact.redact_text("by %s today" % name)
            self.assertNotIn(name, out)


class Secrets(unittest.TestCase):
    def test_emails(self):
        self.assertEqual(r("mail jane.roe+x@example.co.uk now"), "mail <email> now")

    def test_plugin_ids_are_not_emails(self):
        self.assertEqual(r("autopilot@vobank"), "autopilot@vobank")

    def test_known_token_formats(self):
        samples = [
            "sk-ant-api03-" + "A1b2C3d4E5f6G7h8I9j0" * 2,
            "sk-proj-" + "Zz9Yy8Xx7Ww6Vv5Uu4Tt3",
            "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8",
            "github_pat_" + "11ABCDEFG0123456789_abcdefghij",
            "xoxb-" + "123456789012-abcdefghij",
            "AKIA" + "ABCDEFGHIJKLMNOP",
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
        ]
        for s in samples:
            with self.subTest(s=s[:12]):
                out = r("key " + s + " end")
                self.assertNotIn(s, out)
                self.assertIn("<token>", out)

    def test_bearer(self):
        self.assertEqual(r("Authorization: Bearer abcDEF123456ghiJKL"), "Authorization: <secret> <token>")
        self.assertEqual(r("a bearer of good news"), "a bearer of good news")

    def test_secret_pairs(self):
        self.assertEqual(r("api_key=abcd1234efgh"), "api_key=<secret>")
        self.assertEqual(r('{"password": "hunter22"}'), '{"password": "<secret>"}')
        self.assertEqual(r("PIN=1234 password=9876"), "PIN=1234 password=<secret>")

    def test_token_counts_kept(self):
        self.assertEqual(r("tokens: 12000, input_tokens=5321"), "tokens: 12000, input_tokens=5321")

    def test_private_key_block(self):
        key = "-----BEGIN OPENSSH PRIVATE KEY-----\nAAAAB3NzaC1yc2E\n-----END OPENSSH PRIVATE KEY-----"
        self.assertEqual(r("x\n" + key + "\ny"), "x\n<private-key>\ny")

    def test_uuid_hex_ip(self):
        text = ("session 3f2b8c1e-9a4d-4e6f-8b7a-1c2d3e4f5a6b sha 0123456789abcdef0123456789abcdef01234567 "
                "from 192.168.1.23 and 127.0.0.1")
        self.assertEqual(r(text), "session <uuid> sha <hex> from <ip> and 127.0.0.1")

    def test_high_entropy_string(self):
        self.assertEqual(r("x Qm9vYmFyQmF6MTIzNDU2Nzg5MGFiY2RlZg1Z y"), "x <token> y")

    def test_ordinary_text_kept(self):
        text = ("Commit 3f2a91c: slice 1/6 at 2026-01-01T09:00:00Z, readiness 16/18, version 2.1.330, "
                "a-very-long-kebab-case-identifier-name-here, 5h: 23% · week: 41%")
        self.assertEqual(r(text), text)


class Properties(unittest.TestCase):
    def test_idempotent(self):
        text = r"C:\Users\jdoe\a.txt jdoe jane@example.com api_key=abcd1234efgh 10.0.0.7 ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4"
        once = r(text)
        self.assertEqual(r(once), once)

    def test_counts(self):
        _, counts = redact.redact_text("a@example.com b@example.com /home/jdoe/x", use_auto=False)
        self.assertEqual(counts["email"], 2)
        self.assertEqual(counts["path"], 1)


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.src = self.dir / "run.json"
        self.src.write_text(json.dumps({"cwd": "/home/jdoe/app", "by": "jane@example.com"}), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_preview_shows_diff_and_writes_nothing(self):
        before = sorted(p.name for p in self.dir.iterdir())
        res = run_cli(str(self.src), "--preview", "--no-auto")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("---", res.stdout)
        self.assertIn("+++", res.stdout)
        self.assertIn("<email>", res.stdout)
        self.assertIn("nothing written", res.stderr)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), before)

    def test_output_file(self):
        out = self.dir / "clean.json"
        res = run_cli(str(self.src), "-o", str(out), "--no-auto")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(out.read_text(encoding="utf-8")), {"cwd": "<path>", "by": "<email>"})

    def test_refuses_to_overwrite_input(self):
        res = run_cli(str(self.src), "-o", str(self.src), "--no-auto")
        self.assertEqual(res.returncode, 2)

    def test_check_exit_codes(self):
        self.assertEqual(run_cli(str(self.src), "--check", "--no-auto").returncode, 1)
        clean = self.dir / "clean.txt"
        clean.write_text("nothing personal here\n", encoding="utf-8")
        self.assertEqual(run_cli(str(clean), "--check", "--no-auto").returncode, 0)

    def test_stdin(self):
        res = run_cli("-", "--no-auto", stdin="ping 10.1.2.3\n")
        self.assertEqual(res.stdout, "ping <ip>\n")


class SiteData(unittest.TestCase):
    def test_every_replay_on_the_site_is_clean(self):
        """Nothing under site/assets/replay may need redaction, including this computer's names."""
        files = sorted((ROOT / "site" / "assets" / "replay").glob("*.json"))
        self.assertTrue(files)
        for f in files:
            with self.subTest(f=f.name):
                res = run_cli(str(f), "--check")
                self.assertEqual(res.returncode, 0, res.stderr)

    def test_sample_is_labelled_as_sample(self):
        data = json.loads((ROOT / "site" / "assets" / "replay" / "sample-run.json").read_text(encoding="utf-8"))
        self.assertIs(data.get("sample"), True)
        for lang, text in data["notice"].items():
            self.assertTrue(text.startswith(("SAMPLE", "ESEMPIO", "ОБРАЗЕЦ")), lang)


if __name__ == "__main__":
    unittest.main()
