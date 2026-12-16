import csv
import io

import pytest

import listclean
from listclean import ListError, clean, clean_email, identity

LIST = """Name,Email,Phone,Company
Dana Reyes, Dana.Reyes@Example.com ,,Northwind
Sam Okafor,sam@gmial.com,555-0100,
dana reyes,dana.reyes@example.com,555-0199,
,not-an-email,,
Lee,,555-0123,Acme
Front desk,info@acme.test,,Acme
Kim,<mailto:kim@example.org>,,
"""


def test_clean_email_tidies_and_fixes_known_typos():
    assert clean_email("  <Dana@Example.COM>. ") == ("dana@example.com", False)
    assert clean_email("mailto:kim@example.org") == ("kim@example.org", False)
    assert clean_email("sam@gmial.com") == ("sam@gmail.com", True)
    assert clean_email("sam @ yahoo.con") == ("sam@yahoo.com", True)
    assert clean_email("") == ("", False)


def test_identity_only_folds_gmail_when_asked():
    assert identity("j.smith+news@gmail.com", True) == identity("jsmith@googlemail.com", True) == "jsmith@gmail.com"
    assert identity("j.smith+news@gmail.com", False) == "j.smith+news@gmail.com"
    assert identity("j.smith@example.com", True) == "j.smith@example.com"


def test_clean_merges_rejects_and_reports():
    kept, rejected, report = clean(LIST)
    assert kept[0] == ["Name", "Email", "Phone", "Company"]
    assert [row[1] for row in kept[1:]] == ["dana.reyes@example.com", "sam@gmail.com", "info@acme.test", "kim@example.org"]
    assert kept[1] == ["Dana Reyes", "dana.reyes@example.com", "555-0199", "Northwind"]  # blank phone filled from the duplicate
    assert (report.rows_in, report.kept, report.merged, report.rejected) == (7, 4, 1, 2)
    assert report.reasons == {"invalid email": 1, "no email": 1}
    assert report.fixed == [(3, "sam@gmial.com", "sam@gmail.com")]
    assert report.roles == [(7, "info@acme.test")]
    assert [row[-1] for row in rejected] == ["reason", "invalid email", "no email"]


def test_already_clean_list_is_unchanged():
    text = "email,name\na@example.com,A\nb@example.com,B\n"
    kept, rejected, report = clean(text)
    assert listclean.to_csv(kept) == text and len(rejected) == 1 and not report.changed


def test_semicolon_files_short_rows_and_named_columns():
    text = "name;work mail;email\nA;a@work.test;a@home.test\nB;b@work.test\n"
    kept, _, report = clean(text, column="Work Mail")
    assert [row[1] for row in kept[1:]] == ["a@work.test", "b@work.test"] and kept[2][2] == ""
    assert report.kept == 2


def test_gmail_aliases_merge_only_with_the_flag():
    text = "email\nj.smith@gmail.com\njsmith+shop@gmail.com\n"
    assert clean(text)[2].merged == 0
    kept, _, report = clean(text, gmail_aliases=True)
    assert report.merged == 1 and kept[1] == ["j.smith@gmail.com"]


@pytest.mark.parametrize(
    "text, column, message",
    [("", None, "empty"), ("name,phone\nA,1\n", None, "no email column"), ("email\na@b.co\n", "mail", "no column named 'mail'")],
)
def test_unusable_files_explain_themselves(text, column, message):
    with pytest.raises(ListError, match=message):
        clean(text, column)


def test_quoted_commas_survive_the_round_trip():
    text = 'email,company\na@example.com,"Acme, Inc."\n'
    kept, _, _ = clean(text)
    assert next(csv.reader(io.StringIO(listclean.to_csv(kept).splitlines()[1]))) == ["a@example.com", "Acme, Inc."]


def test_cli_writes_files_and_check_mode(tmp_path, capsys):
    source = tmp_path / "list.csv"
    source.write_text("﻿" + LIST, encoding="utf-8")  # Excel adds a byte-order mark
    out, rejects = tmp_path / "clean.csv", tmp_path / "rejects.csv"

    assert listclean.main([str(source), "-o", str(out), "--rejects", str(rejects)]) == 0
    assert out.read_text().splitlines()[0] == "Name,Email,Phone,Company" and len(out.read_text().splitlines()) == 5
    assert "invalid email" in rejects.read_text()
    err = capsys.readouterr().err
    assert "7 rows in, 4 kept" in err and "line 3: sam@gmial.com -> sam@gmail.com" in err and "shared mailboxes" in err

    assert listclean.main([str(source), "--check"]) == 1
    assert listclean.main([str(out), "--check"]) == 0
    assert capsys.readouterr().out == ""
    assert listclean.main([str(tmp_path / "missing.csv")]) == 2
