"""Personal-data leak guard for the repository.

Runs as a pre-commit hook and in CI. It blocks:
  * document files (PDF, e-mail, images, office files) unless listed in .guard-allow;
  * coordinates written with 4+ decimals (a home location), except in .guard-allow files;
  * Spanish DNI/NIE with a valid check letter, IBANs with a valid checksum,
    card numbers passing Luhn, Spanish number plates, phone numbers and e-mail addresses;
  * any line of your private denylist (names, e-mail, home coordinates, postal code...): a file
    outside the repository whose path is in `git config marketscout.denylist`.

A line containing the marker "pii-allow" is skipped; use it only for documented false positives.
"""
from __future__ import annotations

from dataclasses import dataclass
import fnmatch
from pathlib import Path
import re
import subprocess

DOCUMENT_SUFFIXES = {".pdf", ".eml", ".msg", ".jpg", ".jpeg", ".png", ".heic", ".tif", ".tiff",
                     ".doc", ".docx", ".xls", ".xlsx", ".odt", ".ods", ".zip", ".cms"}
ALLOWED_EMAIL_DOMAINS = {"example.com", "example.org", "example.net", "users.noreply.github.com",
                         "anthropic.com"}
DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"
MARKER = "pii-allow"

DNI = re.compile(r"(?<![A-Z0-9])(\d{8})[- ]?([A-Z])(?![A-Z0-9])")
NIE = re.compile(r"(?<![A-Z0-9])([XYZ])[- ]?(\d{7})[- ]?([A-Z])(?![A-Z0-9])")
IBAN = re.compile(r"(?<![A-Z0-9])([A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?)(?![A-Z0-9])")
CARD = re.compile(r"(?<!\d)(\d(?:[ -]?\d){12,18})(?!\d)")
PLATE = re.compile(r"(?<![A-Z0-9])(\d{4}[ -]?[BCDFGHJKLMNPRSTVWXYZ]{3})(?![A-Z0-9])")
PHONE = re.compile(r"(?<![\d+])((?:\+34[ -]?)?[6789]\d{2}[ -]?\d{3}[ -]?\d{3})(?!\d)")
COORD = re.compile(r"(?<![\d.])-?\d{1,3}\.\d{4,}\s*,\s*-?\d{1,3}\.\d{4,}")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")


@dataclass
class Finding:
    path: str
    line: int
    kind: str
    sample: str

    def __str__(self):
        return f"{self.path}:{self.line}: {self.kind} ({self.sample})"


def _mask(value):
    value = value.strip()
    return value[:2] + "…" + value[-1:] if len(value) > 4 else "…"


def _dni_ok(number, letter):
    return DNI_LETTERS[int(number) % 23] == letter


def _iban_ok(text):
    compact = text.replace(" ", "")
    if not 15 <= len(compact) <= 34:
        return False
    rearranged = compact[4:] + compact[:4]
    digits = "".join(str(int(ch, 36)) for ch in rearranged)
    return int(digits) % 97 == 1


def _luhn_ok(text):
    digits = [int(d) for d in re.sub(r"\D", "", text)]
    if len(set(digits)) < 3:
        return False
    total = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2:
            digit *= 2
            digit -= 9 if digit > 9 else 0
        total += digit
    return total % 10 == 0


def scan_text(text, path="<text>", denylist=()):
    findings = []
    lowered_deny = [(d, d.lower()) for d in denylist if len(d) >= 4]
    for number, raw in enumerate(text.splitlines(), 1):
        if MARKER in raw:
            continue
        line = raw.upper()
        hit = lambda kind, value: findings.append(Finding(path, number, kind, _mask(value)))
        for m in DNI.finditer(line):
            if _dni_ok(m.group(1), m.group(2)):
                hit("DNI", m.group(0))
        for m in NIE.finditer(line):
            if _dni_ok(str("XYZ".index(m.group(1))) + m.group(2), m.group(3)):
                hit("NIE", m.group(0))
        for m in IBAN.finditer(line):
            if _iban_ok(m.group(1)):
                hit("IBAN", m.group(1))
        for m in CARD.finditer(raw):
            if _luhn_ok(m.group(1)):
                hit("card number", m.group(1))
        for m in PLATE.finditer(line):
            hit("number plate", m.group(1))
        for m in PHONE.finditer(raw):
            hit("phone number", m.group(1))
        for m in EMAIL.finditer(raw):
            domain = m.group(1).lower()
            if not any(domain == d or domain.endswith("." + d) for d in ALLOWED_EMAIL_DOMAINS):
                hit("e-mail", m.group(0))
        for m in COORD.finditer(raw):
            hit("coordinates", m.group(0))
        lowered = raw.lower()
        for original, needle in lowered_deny:
            if needle in lowered:
                hit("private denylist entry", original)
    return findings


def denylist(path=None):
    """Lines of the private denylist file. Returns [] if not configured."""
    if path is None:
        r = subprocess.run(["git", "config", "--get", "marketscout.denylist"], capture_output=True, text=True)
        path = r.stdout.strip() or None
    if not path or not Path(path).expanduser().exists():
        return []
    lines = Path(path).expanduser().read_text().splitlines()
    return sorted({l.strip() for l in lines if l.strip() and not l.startswith("#") and len(l.strip()) >= 4})


def _allowed(path, root):
    allow_file = root / ".guard-allow"
    if not allow_file.exists():
        return False
    patterns = [p.strip() for p in allow_file.read_text().splitlines() if p.strip() and not p.startswith("#")]
    return any(fnmatch.fnmatch(path, pattern) for pattern in patterns)


def scan_paths(paths, root, denylist=(), staged=False):
    findings = []
    for path in paths:
        suffix = Path(path).suffix.lower()
        if suffix in DOCUMENT_SUFFIXES and not _allowed(path, root):
            findings.append(Finding(path, 0, "document file", path))
            continue
        try:
            if staged:
                content = subprocess.run(["git", "show", f":{path}"], cwd=root, capture_output=True,
                                         check=True).stdout
            else:
                content = (root / path).read_bytes()
        except (OSError, subprocess.CalledProcessError):
            continue
        if b"\0" in content[:4096]:
            continue
        findings += scan_text(content.decode("utf-8", errors="replace"), path, denylist)
    return findings


def git_files(root, staged):
    command = (["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"] if staged
               else ["git", "ls-files", "--cached", "--others", "--exclude-standard"])
    out = subprocess.run(command, cwd=root, capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line]


def main(paths=None, staged=False):
    root = Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                               check=True).stdout.strip())
    deny = denylist()
    paths = paths or git_files(root, staged=staged)
    findings = scan_paths(paths, root, deny, staged=staged)
    for f in findings:
        print(f)
    if findings:
        print("guard: personal data found; nothing committed. Fix it or mark a documented false "
              f"positive with '{MARKER}'.")
        return 1
    note = "" if deny else " (no private denylist: git config marketscout.denylist <file>)"
    print(f"guard: {len(paths)} file(s) clean{note}")
    return 0
