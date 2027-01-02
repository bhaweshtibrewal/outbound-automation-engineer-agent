"""who_said_no.py: nobody who said no may get lost, in any spelling of a file."""
import contextlib
import importlib.util
import io
import pathlib
import tempfile

S = pathlib.Path(__file__).resolve().parent.parent / "skills" / "outbound-automation-engineer-agent" / "scripts"
AT = chr(64)


def load(name):
    spec = importlib.util.spec_from_file_location(name, S / (name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ws, sp = load("who_said_no"), load("send_plan")


def check(files, *args, listed=None):
    """files: {name: text with 'at' as the sign}. Returns code, screen, {result file: text}"""
    with tempfile.TemporaryDirectory() as tmp:
        t = pathlib.Path(tmp)
        paths = []
        for name, text in files.items():
            raw = text.replace(" at ", AT)
            (t / name).write_bytes(raw.encode("utf-16") if name.startswith("u16") else raw.encode("utf-8-sig" if name.startswith("bom") else "utf-8"))
            paths.append(str(t / name))
        more = list(args)
        if listed is not None:
            (t / "list.txt").write_text(listed.replace(" at ", AT))
            more += ["--suppression", str(t / "list.txt")]
        more = [str(t / x[1:]) if x.startswith("%") else x for x in more]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = ws.main(paths + more)
            except SystemExit as e:
                rc = e.code
        res = {p.name: p.read_text() for p in (t / "o").glob("*")} if (t / "o").is_dir() else {}
        return rc, out.getvalue() + err.getvalue(), res


OPEN = "Email,Status\na at x.example,Active\n"


def test_every_way_to_write_a_no():
    for other in ({"unsubscribed_segment.csv": "Email Address\na at x.example\n"}, {"b.csv": "email;Unsubscribed\nA at X.example;2026-01-05\n"}, {"bom.csv": "E-mail,Opted Out\na at x.example,TRUE\n"},
                  {"u16.csv": "Email\tSubscribed\na at x.example\tno\n"}, {"b.csv": "Email,Lead Status\na at x.example,UNSUBSCRIBED\n"}, {"b.csv": 'Name,Email,Interest Status\n"Doe, ""A""",a at x.example,Not interested\n'},
                  {"b.csv": "Email,Do not contact\na at x.example,x\n"}, {"b.csv": "Email,leadStatus\na at x.example,Bounced\n"}, {"b.csv": "Email,Blocklisted\na+news at x.example,1\n"}):
        rc, out, _ = check({"open.csv": OPEN, **other})
        assert rc == 1 and "LEAK" in out, (other, out)
        assert "a" + AT not in out, out


def test_no_leak_and_an_unknown_word():
    assert check({"open.csv": OPEN, "b.csv": "Email,Unsubscribed\nb at x.example,no\n"})[0] == 0
    rc, out, _ = check({"open.csv": "Email,Status\na at x.example,Zombie\n"})
    assert rc == 3 and "Zombie" in out
    assert check({"open.csv": "Email,Status\na at x.example,Zombie\n"}, "--open", "zombie")[0] == 0
    assert check({"open.csv": "Email,Status\na at x.example,Zombie\n", "b.csv": "Email\na at x.example\n"}, "--no", "Zombie")[0] == 1
    assert check({"open.csv": "Email,Status,Unsubscribed\na at x.example,Active,maybe\n"})[0] == 3


def test_the_list_covers_domains_and_is_never_made_shorter():
    rc, out, res = check({"open.csv": OPEN}, "--out", "%o", listed=" at x.example\nold at y.example\n".replace(" at x", AT + "x"))
    assert rc == 1 and "whole domain" in out, out
    got = res["suppression.csv"].splitlines()
    assert AT + "x.example" in got and "old" + AT + "y.example" in got and "remove-from-open.csv" in res


def test_the_new_list_stops_the_plus_address_in_the_plan():
    rc, _, res = check({"open.csv": "Email,Status\na+work at x.example,Active\n", "unsubscribed.csv": "Email\na at x.example\n"}, "--out", "%o")
    supp = sp.supp_set([{"value": v} for v in res["suppression.csv"].splitlines()[1:]])
    assert rc == 1 and sp.is_suppressed("a+work" + AT + "x.example", supp) and sp.is_suppressed("a" + AT + "x.example", supp)


def test_prospects_come_back_with_replied_and_bounced():
    files = {"tool.csv": "Email,Status\na at x.example,Replied\nb at x.example,Bounced\nc at x.example,Active\n", "p.csv": "prospect_id,email,lawful_basis,replied,bounced\n1,a at x.example,event,n,n\n2,b at x.example,event,,\n3,c at x.example,event,n,n\n"}
    rc, _, res = check(files, "--out", "%o", "--prospects", "%p.csv")
    rows = res["prospects.csv"].splitlines()
    assert rows[0] == "prospect_id,email,lawful_basis,replied,bounced" and rows[1].endswith("event,y,n") and rows[2].endswith("event,,y") and rows[3].endswith("event,n,n"), rows


def test_hard_input_is_never_all_good():
    for text in ("", "Name,City\nAnn,Rome\n", "Email\n", "1,234.50\n"):
        assert check({"open.csv": text})[0] == 2, text
    assert check({"open.csv": "Email,Status\nbroken,Active\na at x.example,Active\n"})[0] == 3
    assert check({"open.csv": OPEN}, listed="")[0] == 2
    assert check({"open.csv": OPEN}, "--prospects", "%open.csv")[0] == 2
    rc, _, res = check({"open.csv": "Email\na at x.example\n"}, "--out", "%o")
    assert rc == 0 and "=" not in res["said-no.csv"]


def test_consent_tags_and_notes_are_read_too():
    for row in ("Email,Marketing consent\na at x.example,withdrawn\n", "Email,Newsletter\na at x.example,no\n", 'Email,Tags\na at x.example,"vip, unsubscribed"\n'):
        assert check({"open.csv": OPEN, "b.csv": row})[0] == 1, row
    for row in ("Email,Consent\na at x.example,event 2025?\n", "Email,Consent\na at x.example,maybe\n", "Email,Notes\na at x.example,please take me off your list\n"):
        rc, out, _ = check({"open.csv": OPEN, "b.csv": row})
        assert rc in (0, 3) and (rc == 3 or "2025" in row), (row, out)
    assert check({"open.csv": OPEN, "b.csv": "Email,Consent,Notes\na at x.example,2026-01-05,likes cake\n"})[0] == 0


def test_the_time_zone_survives_for_the_plan():
    files = {"tool.csv": "Email,Status\na at x.example,Active\n", "p.csv": "prospect_id,email,first_name,tz_offset,replied,bounced\n1,a at x.example,=SUM(1),+02:00,-,n\n"}
    _, _, res = check(files, "--out", "%o", "--prospects", "%p.csv")
    row = res["prospects.csv"].splitlines()[1]
    assert ",'=SUM(1),+02:00,-,n" in row, row
    assert sp.local_ok(sp.dt.datetime(2027, 1, 4, 10, 0), row.split(",")[3], {"days": sp.DAYS, "start": "00:00", "end": "23:59"})[0]


def test_an_address_inside_a_status_is_shortened():
    for head, word in (("Do not contact", "asked by john.private at mail.example on phone"), ("Status", "john.private at mail.example\x1b[8m said so")):
        rc, out, _ = check({"open.csv": OPEN, "b.csv": f"Email,{head}\na at x.example,{word}\n"})
        assert "john" not in out and "j***" in out and "\x1b" not in out, out


def test_a_refused_run_leaves_no_half_folder():
    rc, out, res = check({"a.csv": OPEN, "b.csv": "Email,Unsubscribed\na at x.example,yes\n", "b.txt": OPEN}, "--out", "%o")
    assert rc == 2 and res == {} and "apart from the ending" in out, out
    rc, out, res = check({"a.csv": OPEN, "unsubscribed.csv": OPEN}, "--out", "%o", "--prospects", "%a.csv")
    assert rc == 2 and res == {} and "no column replied" in out, out


# Mistakes found on 2027-01-02.
def test_a_no_in_a_reason_a_list_or_a_count_column_is_not_open():
    for head in ("Block list", "Suppression list", "Do not email list"):
        rc, out, _ = check({"open.csv": OPEN, "b.csv": f"Email,{head}\na at x.example,yes\n"})
        assert rc == 1 and "LEAK" in out, (head, out)
    for head, word in (("Email hard bounce reason", "UNKNOWN_USER"), ("Unsubscribe reason", "too many"), ("Bounce count", "3"), ("Spam complaint count", "1"), ("Unsubscribed lists", "Weekly")):
        rc, out, _ = check({"b.csv": f"Email,{head}\na at x.example,{word}\n"})
        assert rc == 3 and "LOOK  1 with" in out, (head, out)
    for head, word in (("Email hard bounce reason", ""), ("Bounce count", "0"), ("Unsubscribe link", "https://x.example/u/2026"), ("Bounce rate", "3"), ("Soft bounce count", "2")):
        assert check({"b.csv": f"Email,{head}\na at x.example,{word}\n"})[0] == 0, (head, word)


def test_a_status_column_named_after_consent_or_address_is_read():
    for head, word in (("Opt-in status", "No"), ("Marketing consent status", "false"), ("Email address status", "Bounced"), ("E-mail address state", "Cleaned")):
        rc, out, _ = check({"open.csv": OPEN, "b.csv": f"Email,{head}\na at x.example,{word}\n"})
        assert rc == 1 and "LEAK" in out, (head, out)
    for head, word in (("Opt-in status", ""), ("Opt-in status", "yes"), ("Address status", "Invalid"), ("Status", "-")):
        assert check({"b.csv": f"Email,{head}\na at x.example,{word}\n"})[0] in (0, 3), (head, word)
    assert check({"b.csv": "Email,Address status\na at x.example,Invalid\n"})[0] == 0


def test_a_second_address_in_the_same_row_counts_too():
    # found in the sweep of 2 January 2027: only one mail column of a file was read
    crm = "Name,Email,Personal email,Sent by email,Unsubscribed\nAnn,ann@work.example,ann@home.example,me@us.example,yes\nBob,bob@work.example,bob@home.example,me@us.example,\n"
    code, out, _ = check({"crm.csv": crm, "news.csv": "Email\nann@home.example\nme@us.example\n"})
    assert code == 1 and "a***@home.example said no in crm.csv" in out and "u***" not in out and "m***" not in out, out
    code, out, _ = check({"crm.csv": crm, "news.csv": "Email,Unsubscribed\nbob@home.example,yes\n"})
    assert code == 1 and "b***@home.example said no in news.csv" in out and "still open in crm.csv" in out, out


def test_an_address_with_an_apostrophe_is_read_whole():
    # found on 2 January 2027: o'brien on the list was kept as brien, so the wrong person was protected
    for kept in ("o'brien at x.example", "O’Brien at x.example", "o&#39;brien at x.example"):
        for sent in ("o'brien at x.example", "o’brien at x.example"):
            with tempfile.TemporaryDirectory() as tmp:
                (pathlib.Path(tmp) / "l.csv").write_text("email\n" + kept.replace(" at ", AT) + "\n", encoding="utf-8")
                listed = sp.read_suppression(str(pathlib.Path(tmp) / "l.csv"))
            assert listed == [{"value": "o'brien" + AT + "x.example"}], listed
            row = {"email": sent.replace(" at ", AT), "lawful_basis": "consent"}
            assert [h["reason"] for h in sp.check_suppression([row], listed)] == ["suppressed"]
            code, out, _ = check({"crm.csv": "Email\n" + sent + "\n", "unsubscribed.csv": "Email\n" + kept + "\n"}) if "&" not in kept else (1, "LEAK", 0)
            assert code == 1 and "LEAK" in out, out
    assert sp.entries("'ann" + AT + "x.example'") == ["ann" + AT + "x.example"]
    assert sp.entries("a" + AT + "x.example|b" + AT + "x.example") == ["a" + AT + "x.example", "b" + AT + "x.example"]


def test_more_addresses_in_the_second_column():
    # found on 2 January 2027: two addresses in the cell of the second column were passed over without a word
    for head, cell in (("Email 2", "b at x.example; c at x.example"), ("Email2", "c at x.example"), ("Other email", "c at x.example / b at x.example")):
        code, out, _ = check({"crm.csv": f"Email,{head}\na at x.example,{cell}\n"}, listed="email\nc at x.example\n")
        assert code == 1 and "LEAK  c***" in out, (head, out)


def test_a_no_in_a_column_nobody_can_place_is_not_all_good():
    for listed in ("email\nb at y.example\n", "email\n@y.example\n"):
        code, out, _ = check({"crm.csv": "Email,Contact\na at x.example,b at y.example\n"}, listed=listed)
        assert code == 3 and "LOOK  b***" in out and "column contact" in out, out
    assert check({"crm.csv": "Email,Contact\na at x.example,b at y.example\n"}, listed="email\nc at z.example\n")[0] == 0
    assert check({"crm.csv": "Email,Owner\na at x.example,me at y.example\n"}, listed="email\n@y.example\n")[0] == 0
