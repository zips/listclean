"""listclean: clean and de-duplicate a contact list before it goes into a CRM or newsletter tool.

Reads a CSV, fixes what can be fixed safely, merges duplicate people, sets aside
rows that cannot be used, and reports exactly what it did. Standard library only.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

__version__ = "0.1.0"

EMAIL = re.compile(r"^[a-z0-9._%+'-]+@[a-z0-9-]+(\.[a-z0-9-]+)+$")

# Misspelled domains seen constantly in sign-up forms, and what was meant.
TYPOS = {
    "gmial.com": "gmail.com", "gmai.com": "gmail.com", "gamil.com": "gmail.com", "gmail.con": "gmail.com",
    "gmail.co": "gmail.com", "gnail.com": "gmail.com", "hotmial.com": "hotmail.com", "hotmai.com": "hotmail.com",
    "hotmail.con": "hotmail.com", "yahooo.com": "yahoo.com", "yaho.com": "yahoo.com", "yahoo.con": "yahoo.com",
    "outlok.com": "outlook.com", "outlook.con": "outlook.com", "icloud.con": "icloud.com", "iclould.com": "icloud.com",
}

# Shared mailboxes. They are valid, but rarely a person you meant to email.
ROLES = {"info", "admin", "sales", "support", "contact", "hello", "office", "noreply", "no-reply", "billing", "team"}

GMAIL = {"gmail.com", "googlemail.com"}


class ListError(ValueError):
    """The file cannot be processed. The message says why."""


@dataclass
class Report:
    rows_in: int = 0
    kept: int = 0
    merged: int = 0  # duplicate rows folded into an earlier row
    rejected: int = 0
    fixed: list[tuple[int, str, str]] = field(default_factory=list)  # line, before, after
    roles: list[tuple[int, str]] = field(default_factory=list)
    reasons: dict[str, int] = field(default_factory=dict)

    @property
    def changed(self) -> bool:
        return bool(self.merged or self.rejected or self.fixed)


def clean_email(raw: str) -> tuple[str, bool]:
    """Return the tidied address and whether a domain typo was corrected."""
    value = raw.strip().strip("<>\"' .,;").lower()
    if value.startswith("mailto:"):
        value = value[7:]
    value = value.replace(" ", "")
    local, at, domain = value.rpartition("@")
    if at and domain in TYPOS:
        return f"{local}@{TYPOS[domain]}", True
    return value, False


def identity(email: str, gmail_aliases: bool) -> str:
    """The key two rows must share to count as the same person."""
    local, _, domain = email.partition("@")
    if gmail_aliases and domain in GMAIL:
        return local.split("+")[0].replace(".", "") + "@gmail.com"
    return email


def find_email_column(header: list[str], wanted: str | None) -> int:
    names = [name.strip().lower() for name in header]
    if wanted is not None:
        if wanted.strip().lower() not in names:
            raise ListError(f"no column named {wanted!r}; columns are: {', '.join(header)}")
        return names.index(wanted.strip().lower())
    matches = [i for i, name in enumerate(names) if "email" in name or "e-mail" in name]
    if not matches:
        raise ListError(f"no email column found; use --column. Columns are: {', '.join(header)}")
    return matches[0]


def clean(text: str, column: str | None = None, gmail_aliases: bool = False) -> tuple[list[list[str]], list[list[str]], Report]:
    """Clean CSV text. Returns (kept rows with header, rejected rows with header, report)."""
    first_line = text.lstrip().split("\n", 1)[0]
    delimiter = max(",;\t", key=first_line.count)  # whichever separates the header; comma on a tie
    rows = [row for row in csv.reader(io.StringIO(text), delimiter=delimiter) if any(cell.strip() for cell in row)]
    if not rows:
        raise ListError("the file is empty")
    header = [cell.strip() for cell in rows[0]]
    at = find_email_column(header, column)

    report = Report()
    kept: dict[str, list[str]] = {}
    rejected: list[list[str]] = [header + ["reason"]]

    for line, raw in enumerate(rows[1:], start=2):
        report.rows_in += 1
        row = [cell.strip() for cell in raw] + [""] * (len(header) - len(raw))
        row = row[: len(header)]
        original = row[at]
        email, fixed = clean_email(original)

        reason = ""
        if not email:
            reason = "no email"
        elif not EMAIL.match(email) or ".." in email:
            reason = "invalid email"
        if reason:
            report.rejected += 1
            report.reasons[reason] = report.reasons.get(reason, 0) + 1
            rejected.append(row + [reason])
            continue

        if fixed:
            report.fixed.append((line, original, email))
        row[at] = email
        key = identity(email, gmail_aliases)
        if key in kept:
            # Same person again: keep the first row, fill its blanks from this one.
            first = kept[key]
            for index, cell in enumerate(row):
                if not first[index] and cell:
                    first[index] = cell
            report.merged += 1
            continue
        if email.split("@")[0] in ROLES:
            report.roles.append((line, email))
        kept[key] = row

    report.kept = len(kept)
    return [header, *kept.values()], rejected, report


def to_csv(rows: list[list[str]]) -> str:
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue()


def summary(report: Report) -> str:
    lines = [
        f"{report.rows_in} rows in, {report.kept} kept",
        f"  {report.merged} duplicates merged",
        f"  {report.rejected} rejected" + (f" ({', '.join(f'{n} {why}' for why, n in sorted(report.reasons.items()))})" if report.reasons else ""),
        f"  {len(report.fixed)} domain typos fixed",
    ]
    lines += [f"    line {line}: {before} -> {after}" for line, before, after in report.fixed]
    if report.roles:
        lines.append(f"  {len(report.roles)} shared mailboxes kept (check these are wanted)")
        lines += [f"    line {line}: {email}" for line, email in report.roles]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="listclean", description="Clean and de-duplicate a contact CSV.")
    parser.add_argument("source", help="CSV file to clean, or - for standard input")
    parser.add_argument("-o", "--output", help="where to write the clean list (default: standard output)")
    parser.add_argument("--rejects", help="write the rows that were set aside, with the reason, to this file")
    parser.add_argument("--column", help="name of the email column (default: the first one with 'email' in its name)")
    parser.add_argument("--gmail-aliases", action="store_true", help="treat j.smith+news@gmail.com and jsmith@gmail.com as one person")
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 if the list needs cleaning")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    try:
        text = sys.stdin.read() if args.source == "-" else Path(args.source).read_text(encoding="utf-8-sig")
        kept, rejected, report = clean(text, args.column, args.gmail_aliases)
    except (OSError, UnicodeDecodeError, ListError) as exc:
        print(f"listclean: {exc}", file=sys.stderr)
        return 2

    sys.stderr.write(summary(report))
    if args.check:
        return 1 if report.changed else 0
    if args.output:
        Path(args.output).write_text(to_csv(kept), encoding="utf-8")
    else:
        sys.stdout.write(to_csv(kept))
    if args.rejects and len(rejected) > 1:
        Path(args.rejects).write_text(to_csv(rejected), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
