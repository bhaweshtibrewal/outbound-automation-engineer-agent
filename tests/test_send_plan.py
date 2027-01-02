import copy
import datetime as dt
import importlib.util
import pathlib

P = pathlib.Path(__file__).resolve().parents[1] / "skills/outbound-automation-engineer-agent/scripts/send_plan.py"
spec = importlib.util.spec_from_file_location("send_plan", P)
sp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sp)

CONFIG = {
    "mode": "test",
    "test_inbox": "owner" + "@" + "example.com",
    "company": "Sample Studio Tools",
    "postal_address": "1 Sample Road, Sample Town",
    "unsubscribe": "Reply stop to opt out.",
    "senders": [{"id": "s1", "name": "Sample Sender", "address": "sender1" + "@" + "example.com", "daily_cap": 2}],
    "per_domain_daily_cap": 5,
    "batch_size": 10,
    "window": {"start": "10:30", "end": "16:20", "days": ["mon", "tue", "wed", "thu", "fri"]},
    "sequence": [{"step": 1, "gap_days": 0}, {"step": 2, "gap_days": 6}],
}
TEMPLATES = {
    "1": {"subject": "A question for {company_name}",
          "lines": ["Hi {first_name},", "I read {public_quote}.", "{sender_name}", "{company}",
                    "{postal_address}", "{unsubscribe}"]},
    "2": {"subject": "Following up",
          "lines": ["!Hi {first_name},", "One more idea.", "{sender_name}", "{postal_address}", "{unsubscribe}"]},
}
def addr(local, dom="example.net"):
    return local + "@" + dom


NOW = dt.datetime(2027, 3, 3, 12, 0)  # a Wednesday, 12:00 UTC


def pr(pid, email=None, **kw):
    row = {"prospect_id": pid, "email": email or pid + "@example.net", "lawful_basis": "legitimate interest",
           "owner": "s1", "tz_offset": "+00:00", "step": "0", "last_sent": "", "replied": "n", "bounced": "n",
           "first_name": "Sam", "company_name": "Sample Co", "public_quote": "your note on faster bookings"}
    row.update(kw)
    return row


def run(prospects, supp=(), config=None, live=False, now=NOW):
    return sp.plan(config or CONFIG, TEMPLATES, prospects, [{"value": v} for v in supp], now, live)


def live_config():
    c = copy.deepcopy(CONFIG)
    c["mode"] = "live"
    return c


def test_suppressed_stays_suppressed_under_live():
    rows, skipped = run([pr("a"), pr("b", addr("b", "blocked.example.org"))], supp=[addr("a"), "@blocked.example.org"],
                        config=live_config(), live=True)
    assert rows == [] and {s["reason"] for s in skipped} == {"suppressed"}


def test_test_mode_is_default_and_reroutes():
    c = copy.deepcopy(CONFIG)
    del c["mode"]
    rows, _ = run([pr("a")], config=c)
    assert rows[0]["mode"] == "test" and rows[0]["to"] == addr("owner", "example.com")
    assert rows[0]["intended_to"] == addr("a")


def test_live_flag_without_live_config_is_refused():
    try:
        run([pr("a")], live=True)
    except sp.Refused as exc:
        assert "not live" in str(exc)
    else:
        raise AssertionError("expected refusal")


def test_live_refused_without_postal_address():
    c = live_config()
    c["postal_address"] = ""
    try:
        run([pr("a")], config=c, live=True)
    except sp.Refused as exc:
        assert "postal_address" in str(exc)
    else:
        raise AssertionError("expected refusal")


def test_live_mode_addresses_the_real_recipient():
    rows, _ = run([pr("a")], config=live_config(), live=True)
    assert rows[0]["to"] == addr("a") and rows[0]["mode"] == "live"


def test_kill_switch_stops_everything():
    c = copy.deepcopy(CONFIG)
    c["kill_switch"] = True
    try:
        run([pr("a")], config=c)
    except sp.Refused as exc:
        assert "kill switch" in str(exc)
    else:
        raise AssertionError("expected refusal")


def test_sender_cap_counts_todays_sends():
    rows, skipped = run([pr("x", step="1", last_sent="2027-03-03"), pr("a"), pr("b"), pr("c")])
    assert len(rows) == 1 and sum(s["reason"] == "sender cap reached" for s in skipped) == 2


def test_domain_cap():
    c = copy.deepcopy(CONFIG)
    c["per_domain_daily_cap"] = 1
    c["senders"][0]["daily_cap"] = 9
    rows, skipped = run([pr("a"), pr("b"), pr("c", addr("c", "other.example.org"))], config=c)
    assert len(rows) == 2 and any(s["reason"] == "domain cap reached" for s in skipped)


def test_local_window_and_working_days():
    _, skipped = run([pr("a", tz_offset="+06:00")])  # 18:00 locally
    assert skipped[0]["reason"] == "outside the local send window"
    _, skipped = run([pr("a")], now=dt.datetime(2027, 3, 6, 12, 0))  # a Saturday
    assert skipped[0]["reason"] == "not a working day locally"
    _, skipped = run([pr("a", tz_offset="")])
    assert skipped[0]["reason"] == "no time zone offset"


def test_reply_bounce_basis_and_gap_stop_the_row():
    rows, skipped = run([pr("r", replied="y"), pr("b", bounced="yes"), pr("n", lawful_basis=""),
                         pr("g", step="1", last_sent="2027-03-01")])
    assert rows == []
    assert [s["reason"] for s in skipped] == ["replied: sequence stopped", "bounced: sequence stopped",
                                              "no lawful basis", "gap not reached"]


def test_blank_merge_field_drops_line_and_required_blank_skips():
    rows, _ = run([pr("a", public_quote="")])
    assert "I read" not in rows[0]["body"] and "Reply stop to opt out." in rows[0]["body"]
    _, skipped = run([pr("b", step="1", last_sent="2027-02-20", first_name="")])
    assert skipped[0]["reason"] == "required line has a blank field"


def test_lint_flags_missing_unsubscribe_token():
    t = copy.deepcopy(TEMPLATES)
    t["1"]["lines"] = [l for l in t["1"]["lines"] if l != "{unsubscribe}"]
    errs = sp.lint(CONFIG, t)
    assert any("missing {unsubscribe}" in e for e in errs)
    assert sp.lint(CONFIG, TEMPLATES) == []


def test_dedupe_keeps_most_progress():
    rows, merged = sp.dedupe([pr("a", addr("A", "Example.net") + " "), pr("a2", addr("a"), step="2")])
    assert merged == 1 and rows[0]["step"] == "2" and rows[0]["email"] == addr("a")


def test_check_suppression_lists_hits_and_missing_basis():
    hits = sp.check_suppression([pr("a"), pr("b", lawful_basis=""), pr("c")], [{"value": addr("A")}])
    assert [(h["prospect_id"], h["reason"]) for h in hits] == [("a", "suppressed"), ("b", "no lawful basis")]


# Mistakes found on 2026-12-31: a list or a row that was not read gave a plan as if all was well.
import contextlib
import csv
import io
import json
import tempfile


def cli(argv, **files):
    """Run a command in a fresh folder. files: name=text or bytes. Returns (code, stdout and stderr, folder)."""
    tmp = pathlib.Path(tempfile.mkdtemp())
    for name, body in files.items():
        (tmp / name).write_bytes(body if isinstance(body, bytes) else body.encode("utf-8"))
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = sp.main(["--profile", str(tmp / "none.md")] + [str(tmp / x[1:]) if x.startswith("=") else x for x in argv])
    return code, out.getvalue(), tmp


def sheet(*rows):
    fh = io.StringIO()
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    return fh.getvalue()


def plan_cli(supp, prospects=None):
    code, said, tmp = cli(["plan", "--config", "=c", "--templates", "=t", "--prospects", "=p", "--suppression", "=s", "--now",
                           "2027-03-03T12:00", "--out", "=out", "--live"], c=json.dumps(live_config()),
                          t=json.dumps(TEMPLATES), p=prospects or sheet(pr("a", addr("a", "x.example")), pr("z")), s=supp)
    rows = list(csv.DictReader(open(tmp / "out/plan.csv", encoding="utf-8"))) if (tmp / "out/plan.csv").exists() else None
    return code, said, rows


def refused(fn, *words):
    try:
        fn()
    except sp.Refused as exc:
        assert all(w in str(exc) for w in words), exc
    else:
        raise AssertionError("expected refusal")


def test_suppression_list_is_read_however_it_was_saved():
    who = addr("A", "X.example")
    for body in (("﻿value\r\n" + who + "\r\n").encode(), ("value\r\n" + who + "\r\n").encode("utf-16"),
                 "Email\n%s\n" % who, "e-mail,when\n%s ,2026\n" % who, "ADDRESS\n%s\n" % who, "%s\n" % who,
                 "2026-01-02,%s\n" % who, "email;reason\n%s;stop\n" % who, "value\nx.example\n", "x.example\n", "value\n" "@x.example\n",
                 "name\nSam <%s>\n" % who, "Email Address\n​%s\n" % who):
        code, said, rows = plan_cli(body)
        assert code == 0 and [r["prospect_id"] for r in rows] == ["z"], (body, said, rows)


def test_suppression_list_that_cannot_be_read_stops_the_run():
    for body in ("", "value\n", "\n\n", "contact\nsam\n", "value\nsam smith\n", "email,note\n,asked to stop\n",
                 ("value\n" + addr("a") + "\n").encode("utf-16-le"), b"value\n\xe9" b"@x.example\n"):
        code, said, rows = plan_cli(body)
        assert code == 3 and rows is None and "refused" in said, (body, code, said)


def test_missing_or_empty_input_is_exit_2():
    assert cli(["dedupe", "--prospects", "=nope", "--out", "=o"])[0] == 2
    assert cli(["dedupe", "--prospects", "=p", "--out", "=o"], p="email,step\n")[0] == 2
    assert cli(["lint", "--config", "=nope", "--templates", "=nope"])[0] == 2
    assert cli(["lint"])[0] == 2
    assert plan_cli("value\n" "@x.example\n", "prospect_id,email\n")[0] == 2


def test_missing_state_column_stops_and_capital_header_is_read():
    row = pr("a")
    row["Replied"] = "Y"
    del row["replied"]
    code, _, rows = plan_cli("@x.example\n", sheet(row))
    assert code == 0 and rows == []
    del row["Replied"]
    code, said, rows = plan_cli("@x.example\n", sheet(row))
    assert code == 3 and "replied" in said and rows is None


def test_dedupe_keeps_a_reply_and_bounce_of_any_copy():
    for order in (1, -1):
        rows, _ = sp.dedupe([pr("a", step="1", replied="y", last_sent="2027-03-01"),
                             pr("a", step="2", replied="", bounced="hard", last_sent="2027-02-01")][::order])
        assert (rows[0]["step"], rows[0]["replied"], rows[0]["bounced"], rows[0]["last_sent"]) == (
            "2", "y", "hard", "2027-03-01")


def test_dedupe_says_what_it_dropped():
    code, said, _ = cli(["dedupe", "--prospects", "=p", "--out", "=o"], p=sheet(pr("a"), dict(pr("b"), email="")))
    assert code == 0 and "kept 1, merged 0, dropped 1 with no email" in said


def test_out_never_overwrites_an_input():
    code, said, tmp = cli(["check-suppression", "--prospects", "=p", "--suppression", "=s", "--out", "=s"],
                          p=sheet(pr("a")), s="value\n" "@x.example\n")
    assert code == 3 and (tmp / "s").read_text() == "value\n" "@x.example\n"
    assert cli(["dedupe", "--prospects", "=p", "--out", "=p"], p=sheet(pr("a")))[0] == 3


def test_same_address_twice_is_planned_once():
    rows, skipped = run([pr("a"), pr("b", addr("A"))], config=live_config(), live=True)
    assert [r["prospect_id"] for r in rows] == ["a"] and "duplicate" in skipped[0]["reason"]
    rows, skipped = run([pr("a"), pr("b", addr("a"), replied="y")])
    assert rows == [] and len(skipped) == 2
    rows, skipped = run([pr("a"), pr("b", addr("a"), step="1", last_sent="2027-03-02")])
    assert rows == [] and {s["reason"][:9] for s in skipped} == {"duplicate", "gap not r"}


def test_any_word_in_replied_stops_and_no_does_not():
    for v in ("2026-12-03", "booked a call", "X", "TRUE", "Yes"):
        rows, skipped = run([pr("a", replied=v)])
        assert rows == [] and skipped[0]["reason"].startswith("replied: sequence stopped"), v
    for v in ("", "No", "FALSE", "0", "N"):
        assert len(run([pr("a", replied=v)])[0]) == 1, v


def test_bad_rows_are_skipped_with_a_reason():
    for kw, why in ((dict(step="1"), "last send date missing"), (dict(step="1", last_sent="04/01/2027"), "cannot be read"),
                    (dict(step="two"), "whole number"), (dict(last_sent="2027-01-01"), "set the step"),
                    (dict(lawful_basis="None"), "no lawful basis")):
        rows, skipped = run([pr("a", **kw), pr("z")])
        assert [r["prospect_id"] for r in rows] == ["z"] and why in skipped[0]["reason"], (kw, skipped)
    for bad in ("bad", " ", "a@b", "a b" "@x.example"):
        rows, skipped = run([dict(pr("a"), email=bad)], config=live_config(), live=True)
        assert rows == [] and skipped[0]["reason"] == "not an email address", bad


def test_a_row_with_an_extra_comma_is_skipped_not_a_crash():
    code, said, rows = plan_cli("@x.example\n", sheet(pr("z")) + "q,q%s,basis,s1,+00:00,0,,n,n,Q,Q,Q,Q\n" % addr("q"))
    assert code == 0 and [r["prospect_id"] for r in rows] == ["z"], said


def test_now_with_an_offset_is_turned_into_utc_and_bad_now_is_refused():
    rows, skipped = run([pr("a")], now=dt.datetime.fromisoformat("2027-03-03T12:00+05:30"))
    assert rows == [] and skipped[0]["reason"] == "outside the local send window"
    assert cli(["plan", "--config", "c", "--templates", "t", "--prospects", "p", "--suppression", "s", "--now", "noon",
                "--out", "o"])[0] == 3


def test_lint_catches_a_gap_in_the_step_numbers():
    c = copy.deepcopy(CONFIG)
    c["sequence"][1]["step"] = 3
    assert any("numbered" in e for e in sp.lint(c, dict(TEMPLATES, **{"3": TEMPLATES["2"]})))


def test_no_file_is_written_over():
    keep = "value\nno" + chr(64) + "example.org\n"
    code, said, tmp = cli(["dedupe", "--prospects", "=p", "--out", "=old"], p=sheet(pr("a")), old=keep)
    assert code == 3 and "exists already" in said and (tmp / "old").read_text() == keep, said
    code, said, tmp = cli(["check-suppression", "--prospects", "=p.csv", "--suppression", "=s", "--out", "=P.csv"], **{"p.csv": sheet(pr("a")), "s": keep})
    assert "prospect_id" in (tmp / "p.csv").read_text(), said
    assert code == (3 if len(list(tmp.glob("*.csv"))) == 1 else 0), said  # one file on a Mac or Windows disk, two on Linux


def test_a_second_plan_leaves_the_first_one():
    import json as js
    code, said, tmp = cli(["lint", "--config", "=c", "--templates", "=t"], c=js.dumps(live_config()), t=js.dumps(TEMPLATES), p=sheet(pr("a")), s="@nobody.invalid\n")
    args = [x if not x.startswith("=") else str(tmp / x[1:]) for x in ("plan", "--config", "=c", "--templates", "=t", "--prospects", "=p", "--suppression", "=s", "--now", "2027-03-03T12:00", "--out", "=out")]
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        assert sp.main(args + ["--live"]) == 0
        first = (tmp / "out/plan.csv").read_text()
        assert sp.main(args) == 3
    assert (tmp / "out/plan.csv").read_text() == first and ",live," in first


def test_a_line_break_in_a_name_is_skipped_and_a_formula_gets_a_quote():
    for bad in ("Cat\nBcc: x", "Cat\rBcc: x", "Cat\u2028Bcc: x"):
        rows, skipped = run([pr("a", first_name=bad), pr("b")])
        assert [r["prospect_id"] for r in rows] == ["b"] and "line break in first_name" in skipped[0]["reason"], (bad, skipped)
    code, said, tmp = cli(["dedupe", "--prospects", "=p", "--out", "=o"], p=sheet(pr("a", first_name="=HYPERLINK(1)"), pr("b", tz_offset="-05:00", first_name="-")))
    text = (tmp / "o").read_text()
    assert code == 0 and "'=HYPERLINK(1)" in text and "'-" not in text and "'+" not in text and "-05:00" in text, text


# Mistake found on 2027-01-02: a column called First_Name took the greeting out of every mail and nothing said so.
def test_a_field_that_no_column_has_is_said():
    row = pr("a")
    row["First_Name"] = row.pop("first_name")
    code, said, rows = plan_cli("@nobody.invalid\n", sheet(row))
    assert code == 0 and "Hi" not in rows[0]["body"], rows
    assert "{first_name}" in said and "no column" in said and "{company_name}" not in said and "{company}" not in said, said
    assert "no column" not in plan_cli("@nobody.invalid\n")[1]


def test_a_very_long_web_address_in_a_mail_column_is_read_in_short_time():
    import time
    begin = time.process_time()
    assert not sp.EMAIL.findall("/a" * 20000)
    assert time.process_time() - begin < 6


def test_the_address_that_was_checked_is_the_address_in_the_plan():
    for raw in ("o&#39;brien@example.net", "o&apos;brien@example.net", "o’brien@example.net", " O'Brien@example.net​"):
        rows, skipped = run([dict(pr("a"), email=raw)], config=live_config(), live=True)
        assert not skipped and rows[0]["to"] == rows[0]["intended_to"] == "o'brien@example.net", (raw, rows, skipped)
        rows, skipped = run([dict(pr("a"), email=raw)], supp=["o'brien@example.net"], config=live_config(), live=True)
        assert not rows and skipped[0]["reason"] == "suppressed", raw
