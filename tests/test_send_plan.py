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
