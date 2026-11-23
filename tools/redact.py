#!/usr/bin/env python3
"""Strip personal data from a replay or log before anything is put on the site.

Standard library only. Replaces, with fixed placeholders:

  absolute paths (Windows, UNC, POSIX, file:// URLs)    -> <path>
  user names (from home-directory paths, the current
    account, and every --name you pass)                -> <user>
  machine names (this computer, *.ts.net, *.local)     -> <host>
  email addresses                                      -> <email>
  API keys and tokens (Anthropic, OpenAI, GitHub,
    Slack, AWS, Google, JWT, Bearer, private keys,
    long mixed-case random strings)                    -> <token>
  values of key=value / "key": "value" pairs whose
    key looks secret (token, password, api_key, ...)   -> <secret>
  long hex strings (32+ chars)                         -> <hex>
  UUIDs (session ids)                                  -> <uuid>
  IPv4 addresses (except 127.0.0.1 and 0.0.0.0)        -> <ip>

Usage:
  python tools/redact.py run.json --preview          # show a diff, write nothing
  python tools/redact.py run.json -o clean.json      # write the redacted copy
  python tools/redact.py run.json --check            # exit 1 if anything would change
  python tools/redact.py - < log.txt                 # stdin to stdout

It is a safety net, not a guarantee: always read the --preview diff yourself.
Relative paths, short commit hashes, dates and ordinary words are kept.
"""

from __future__ import annotations

import argparse
import difflib
import getpass
import json
import math
import os
import re
import socket
import sys
from collections import Counter
from pathlib import Path

# ---------------------------------------------------------------------------
# Patterns

PLACEHOLDER = r"<(?:path|user|host|email|token|secret|hex|uuid|ip|private-key)>"

# Windows home directory, user segment may contain spaces: C:\Users\John Smith\...
# Separators may be doubled (JSON-escaped "C:\\Users\\...").
_SEP = r"(?:\\\\|\\|/)"
_HOME_ROOT = r"(?i)\b[A-Z]:" + _SEP + r"(?:Users|Documents and Settings)" + _SEP
# "C:\Users\John Smith\..." (a folder follows, so spaces are part of the name)
WIN_HOME_DIR = re.compile(_HOME_ROOT + r"([^\\/:\"'<>|\r\n\t]{1,64})(?=" + _SEP + r")")
# "C:\Users\john" at the end of a path
WIN_HOME_END = re.compile(_HOME_ROOT + r"([^\\/:\s\"'<>|]{1,64})")
POSIX_HOME = re.compile(r"(?<![\w.~/-])/(?:home|Users)/([^/\s\"'<>]{1,64})")

# Any Windows drive path: folders may contain single spaces (they end with a
# separator), the last part stops at whitespace. Separators may be JSON-escaped.
_WSEG = r"[^\\/:\s\"'<>|*?]+(?: [^\\/:\s\"'<>|*?]+)*"
WIN_PATH = re.compile(r"(?i)\b[A-Z]:" + _SEP + r"(?:" + _WSEG + _SEP + r")*[^\\/:\s\"'<>|*?,;)\]]*")
# \\server\share\... (or JSON-escaped \\\\server\\share)
UNC_PATH = re.compile(r"(?<![\w:\\])(?:\\\\\\\\|\\\\)[\w.$-]+(?:(?:\\\\|\\)[^\\\s\"'<>|]+)+")
POSIX_PATH = re.compile(r"(?<![\w.~/<>-])/(?:[\w.@+-]+/)+[\w.@+-]*")
FILE_URL = re.compile(r"(?i)\bfile:/{2,3}[^\s\"'<>`]{2,}")

EMAIL = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9-]+(?:\.[A-Z0-9-]+)*\.[A-Z]{2,}\b")

PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S
)
TOKEN_PATTERNS = [
    re.compile(r"\bsk-ant-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
]
BEARER = re.compile(r"(?i)\b(bearer|basic)(\s+)([A-Za-z0-9._~+/=-]{8,})")
# A credential, not an ordinary word: has a digit, base64 padding/symbols or inner capitals.
CREDENTIAL_LIKE = re.compile(r"[0-9=+/]|[a-z][A-Z]")

SECRET_KEY = (
    r"[\w-]*(?:token|secret|passw(?:or)?d|pwd|api[_-]?key|apikey|access[_-]?key|"
    r"private[_-]?key|client[_-]?secret|authorization|cookie|session[_-]?id|credential)s?[\w-]*"
)
# key=value, key: value, "key": "value"
SECRET_PAIR = re.compile(
    r"(?i)(\"?\b" + SECRET_KEY + r"\"?)(\s*[:=]\s*\"?)([^\s\"'<>,;&}\]]{4,})"
)
PASSWORD_KEY = re.compile(r"(?i)passw(?:or)?d|pwd|pin\b")

UUID = re.compile(r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
LONG_HEX = re.compile(r"(?i)\b[0-9a-f]{32,}\b")
IPV4 = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?![\d.]*\d)")
SAFE_IPS = {"127.0.0.1", "0.0.0.0"}
HOSTS = re.compile(r"(?i)\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:ts\.net|local|lan|home\.arpa)(?![\w-]|\.[\w-])")
HIGH_ENTROPY = re.compile(r"(?<![\w/+=-])[A-Za-z0-9+/_=-]{32,}(?![\w/+=-])")

# Account names that are too generic to strip everywhere when auto-detected.
GENERIC_NAMES = {
    "root", "user", "users", "admin", "administrator", "guest", "runner", "public",
    "default", "default user", "all users", "shared", "home", "ubuntu", "vagrant", "docker",
}

ORDER = ["private-key", "path", "email", "token", "secret", "uuid", "hex", "ip", "host", "user"]


# ---------------------------------------------------------------------------
# Core


def _entropy(s: str) -> float:
    counts = Counter(s)
    n = len(s)
    return -sum(c / n * math.log2(c / n) for c in counts.values())


def _looks_random(s: str) -> bool:
    if "<" in s or ">" in s:
        return False
    has_digit = any(ch.isdigit() for ch in s)
    has_upper = any(ch.isupper() for ch in s)
    has_lower = any(ch.islower() for ch in s)
    return has_digit and has_upper and has_lower and _entropy(s) >= 3.5


def auto_names() -> tuple[set[str], set[str]]:
    """Names of the current account and computer (never sent anywhere)."""
    users: set[str] = set()
    hosts: set[str] = set()
    for value in (os.environ.get("USERNAME"), os.environ.get("USER"), os.environ.get("LOGNAME")):
        if value:
            users.add(value)
    try:
        users.add(getpass.getuser())
    except Exception:  # pragma: no cover - getuser can fail without a login
        pass
    try:
        users.add(Path.home().name)
    except Exception:  # pragma: no cover
        pass
    for value in (os.environ.get("COMPUTERNAME"), os.environ.get("HOSTNAME")):
        if value:
            hosts.add(value)
    try:
        hosts.add(socket.gethostname())
    except Exception:  # pragma: no cover
        pass
    users = {u for u in users if u and u.lower() not in GENERIC_NAMES and len(u) >= 3}
    hosts = {h.split(".")[0] for h in hosts if h}
    hosts = {h for h in hosts if len(h) >= 3 and h.lower() not in {"localhost"}}
    return users, hosts


def learn_names(text: str) -> set[str]:
    """User names that appear in home-directory paths."""
    found = set()
    for rx in (WIN_HOME_DIR, WIN_HOME_END, POSIX_HOME):
        for m in rx.finditer(text):
            name = m.group(1).strip()
            if not re.search(r"\w", name) or name.lower() in GENERIC_NAMES or re.fullmatch(PLACEHOLDER, name):
                continue
            found.add(name)
            # "John Smith" -> also "John" and "Smith" on their own
            for part in name.split():
                if len(part) >= 3 and part.lower() not in GENERIC_NAMES:
                    found.add(part)
    return found


class Redactor:
    def __init__(self, names=(), hosts=(), use_auto=True):
        self.names = {n for n in names if n}
        self.hosts = {h for h in hosts if h}
        if use_auto:
            u, h = auto_names()
            self.names |= u
            self.hosts |= h
        self.counts: Counter = Counter()

    def _sub(self, kind, rx, text, repl=None):
        def fn(m):
            out = repl(m) if repl else "<%s>" % kind
            if out != m.group(0):
                self.counts[kind] += 1
            return out
        return rx.sub(fn, text)

    def redact(self, text: str) -> str:
        names = set(self.names) | learn_names(text)

        text = self._sub("private-key", PRIVATE_KEY, text)

        # Paths first, so user names inside them disappear with the path.
        text = self._sub("path", FILE_URL, text)
        text = self._sub("path", WIN_PATH, text)
        text = self._sub("path", UNC_PATH, text)
        text = self._sub("path", POSIX_PATH, text)

        text = self._sub("email", EMAIL, text)
        for rx in TOKEN_PATTERNS:
            text = self._sub("token", rx, text)
        text = self._sub("token", BEARER, text, lambda m: (
            m.group(1) + m.group(2) + "<token>" if CREDENTIAL_LIKE.search(m.group(3)) else m.group(0)))

        def secret_value(m):
            key, sep, value = m.group(1), m.group(2), m.group(3)
            if re.fullmatch(PLACEHOLDER, value):
                return m.group(0)
            if not re.search(r"[A-Za-z]", value) and not PASSWORD_KEY.search(key):
                return m.group(0)  # e.g. "tokens: 12000" is a count, not a secret
            return key + sep + "<secret>"
        text = self._sub("secret", SECRET_PAIR, text, secret_value)

        text = self._sub("uuid", UUID, text)
        text = self._sub("hex", LONG_HEX, text)
        text = self._sub("token", HIGH_ENTROPY, text, lambda m: "<token>" if _looks_random(m.group(0)) else m.group(0))
        text = self._sub("ip", IPV4, text, lambda m: m.group(0) if m.group(0) in SAFE_IPS else "<ip>")
        text = self._sub("host", HOSTS, text)

        for host in sorted(self.hosts, key=len, reverse=True):
            rx = re.compile(r"(?i)(?<![\w-])" + re.escape(host) + r"(?![\w-])")
            text = self._sub("host", rx, text)
        for name in sorted(names, key=len, reverse=True):
            rx = re.compile(r"(?i)(?<![\w.-])" + re.escape(name) + r"(?![\w-])")
            text = self._sub("user", rx, text)
        return text


def redact_text(text: str, names=(), hosts=(), use_auto=True) -> tuple[str, Counter]:
    r = Redactor(names=names, hosts=hosts, use_auto=use_auto)
    out = r.redact(text)
    return out, r.counts


# ---------------------------------------------------------------------------
# CLI


def _read(path: str) -> str:
    if path == "-":
        data = sys.stdin.buffer.read()
    else:
        data = Path(path).read_bytes()
    return data.decode("utf-8-sig", errors="surrogateescape")


def _is_json(text: str) -> bool:
    try:
        json.loads(text)
        return True
    except ValueError:
        return False


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="redact.py",
        description="Strip paths, user names, emails, tokens and other personal data from a replay or log.",
    )
    p.add_argument("input", help="file to redact, or - for stdin")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--preview", action="store_true", help="print a unified diff of what would change; write nothing")
    g.add_argument("--check", action="store_true", help="write nothing; exit 1 if anything would be redacted")
    g.add_argument("-o", "--output", help="write the redacted text here (default: stdout)")
    p.add_argument("--name", action="append", default=[], metavar="NAME",
                   help="a user or person name to strip everywhere (repeatable)")
    p.add_argument("--host", action="append", default=[], metavar="HOST",
                   help="a machine name to strip everywhere (repeatable)")
    p.add_argument("--no-auto", action="store_true",
                   help="do not add this computer's account and machine names automatically")
    p.add_argument("--force", action="store_true", help="allow -o to overwrite the input file")
    args = p.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="surrogateescape")
        except (AttributeError, ValueError):  # pragma: no cover
            pass

    try:
        text = _read(args.input)
    except OSError as e:
        print("redact.py: cannot read %s: %s" % (args.input, e.strerror or e), file=sys.stderr)
        return 2

    out, counts = redact_text(text, names=args.name, hosts=args.host, use_auto=not args.no_auto)

    if _is_json(text) and not _is_json(out):
        print("redact.py: the input is JSON but the redacted text is not; nothing written. Please report this.",
              file=sys.stderr)
        return 3

    summary = ", ".join("%s %d" % (k, counts[k]) for k in ORDER if counts.get(k)) or "nothing found"
    label = "<stdin>" if args.input == "-" else args.input

    if args.check:
        if out != text:
            print("redact.py: %s needs redaction: %s" % (label, summary), file=sys.stderr)
            return 1
        print("redact.py: %s is clean" % label, file=sys.stderr)
        return 0

    if args.preview:
        diff = difflib.unified_diff(
            text.splitlines(keepends=True), out.splitlines(keepends=True),
            fromfile=label, tofile=label + " (redacted)",
        )
        for line in diff:
            sys.stdout.write(line if line.endswith("\n") else line + "\n")
        print("redact.py: preview only, nothing written. Replacements: %s" % summary, file=sys.stderr)
        return 0

    if args.output:
        if args.input != "-" and not args.force:
            try:
                if Path(args.output).resolve() == Path(args.input).resolve():
                    print("redact.py: -o is the input file; pass --force to overwrite it", file=sys.stderr)
                    return 2
            except OSError:
                pass
        Path(args.output).write_bytes(out.encode("utf-8", errors="surrogateescape"))
        print("redact.py: wrote %s. Replacements: %s" % (args.output, summary), file=sys.stderr)
    else:
        sys.stdout.flush()
        sys.stdout.buffer.write(out.encode("utf-8", errors="surrogateescape"))  # bytes as read: no newline changes
        sys.stdout.buffer.flush()
        print("redact.py: replacements: %s" % summary, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
