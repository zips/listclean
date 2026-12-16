# listclean

[![CI](https://github.com/zips/listclean/actions/workflows/ci.yml/badge.svg)](https://github.com/zips/listclean/actions/workflows/ci.yml)

Clean and de-duplicate a contact list before it goes into a CRM or newsletter tool.

Give it the CSV you exported from a sign-up form, a spreadsheet or an old system. It fixes what can be fixed safely, merges duplicate people, sets aside rows it cannot use, and tells you exactly what it did. One Python file, no dependencies, and your list never leaves your machine.

```console
$ listclean contacts.csv -o clean.csv --rejects rejects.csv
5 rows in, 3 kept
  1 duplicates merged
  1 rejected (1 invalid email)
  1 domain typos fixed
    line 3: sam@gmial.com -> sam@gmail.com
  1 shared mailboxes kept (check these are wanted)
    line 5: info@acme.test
```

## Install

```bash
pip install git+https://github.com/zips/listclean
```

Python 3.10 or newer.

## What it does

| Step | Detail |
| --- | --- |
| Tidies every cell | Trims stray spaces |
| Normalises emails | Lower case; strips `mailto:`, angle brackets, quotes and trailing punctuation |
| Fixes domain typos | `gmial.com`, `hotmial.com`, `yahoo.con` and other common slips, each one listed in the report |
| Merges duplicates | Rows with the same email become one. The first row wins, and its blank fields are filled from the later ones |
| Rejects unusable rows | No email, or one that is not an address. They go to `--rejects` with the reason |
| Flags shared mailboxes | `info@`, `sales@`, `support@` and similar are kept but listed, since they are rarely a person |

Comma, semicolon and tab separated files are all read, and so are files Excel saved with a byte-order mark.

## Use

```bash
listclean contacts.csv > clean.csv                 # clean list to standard output, report to the terminal
listclean contacts.csv -o clean.csv --rejects rejects.csv
listclean contacts.csv --column "Work email"       # pick the email column by name
listclean contacts.csv --gmail-aliases             # j.smith+news@gmail.com and jsmith@gmail.com are one person
listclean contacts.csv --check                     # write nothing; exit 1 if the list needs cleaning
```

Without `--column`, the first column with "email" in its name is used.

## What it will not do

- It does not check that an address exists or can receive mail. It checks the shape of the address only.
- It only corrects domains on its own short list. It never guesses.
- It matches people by email, not by name, so "Dana Reyes" with two different addresses stays as two rows.

## As a library

```python
from listclean import clean

kept, rejected, report = clean(open("contacts.csv", encoding="utf-8-sig").read())
print(report.kept, report.merged, report.rejected)
```

## Develop

```bash
pip install -e ".[dev]"
pytest
```

MIT licensed.
