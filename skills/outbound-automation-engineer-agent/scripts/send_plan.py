#!/usr/bin/env python3
"""Plan, lint, dedupe and check suppression for a cold outbound engine.

Standard library only. No network. This script NEVER sends anything. It writes a plan for a person or a sending
tool to act on, and only after the owner says yes.

Subcommands:
  lint               --config C --templates T
  dedupe             --prospects P --out OUT
  check-suppression  --prospects P --suppression S --out OUT
  plan               --config C --templates T --prospects P --suppression S --now 2027-01-04T10:45 --out DIR [--live]

Test mode is the default. A plan for live sending needs the config "mode": "live" AND --live, plus a postal address,
an unsubscribe line and a named sender. The suppression list applies in every mode.

prospects.csv columns: prospect_id, email, lawful_basis, owner, tz_offset (like +02:00), step, last_sent (date),
replied (y/n), bounced (y/n), plus any merge fields your templates use.
suppression.csv: a column named value, email, e-mail or address. A plain list with no header line works too. Each entry is an
email or a domain ("@x.example" and "x.example" mean the same). Files saved by Excel or Notepad (UTF-8 with a mark, UTF-16) are read.
A suppression list that is empty, has no known column or holds an entry that cannot be read stops the run.
--out must be new: no file is written over, so an approved plan or a suppression list cannot get lost.
--now is UTC. Each prospect's window is checked in their own local time.

What it does not see: opt-outs that never reached the list, a second address of the same person (a plus address counts
as another address) and subdomains ("@x.example" does not cover mail.x.example). It reads replies and bounces only from the columns.
Exit codes: 0 done, 1 lint errors, 2 nothing could be read, 3 refused.
"""
import argparse
import csv
import datetime as dt
import io
import json
import pathlib
import re
import sys

TOKEN = re.compile(r"\{([a-z_][a-z0-9_]*)\}")
LEFTOVER = re.compile(r"\{[^}]*\}|\[[A-Z_ ]+\]|TODO|XXX")
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
REQUIRED_TOKENS = ("unsubscribe", "postal_address", "sender_name")
YES = {"y", "yes", "true", "1"}
NO = {"", "n", "no", "false", "0", "-"}
NO_BASIS = NO | {"none", "n/a", "na", "unknown", "?", "tbd"}
OUR_FIELDS = ("sender_name", "sender_address", "company", "postal_address", "unsubscribe")  # from the config
STATE = ("prospect_id", "email", "lawful_basis", "owner", "tz_offset", "step", "last_sent", "replied", "bounced")
# An apostrophe counts between two letters only: o'brien is one name, 'ann in quotes is not.
EMAIL = re.compile(r"(?<![\w.])[^@\s<>,;:|\"'()\[\]/][^@\s<>,;:|\"'()\[\]]{0,200}(?:(?<=\w)'(?=\w)[^@\s<>,;:|\"'()\[\]]{1,200}){0,3}@[\w-]+(?:\.[\w-]+)+")
DOMAIN = re.compile(r"(?:\*?@|\*\.)?([\w-]+(?:\.[\w-]+)+)")
ENTRY_COLUMNS = (("value", "email", "e mail", "email address", "e mail address", "domain"), ("address", "name"))
INVISIBLE = {**dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff")), **dict.fromkeys(map(ord, "\u2018\u2019\u02bc"), "'")}  # one apostrophe for all
BROKEN = "_broken"


class Refused(Exception):
    pass


class NothingRead(Exception):
    pass


def read_text(path):
    """Text of a file saved as UTF-8 (with or without a mark) or UTF-16 with a mark. Anything else is refused."""
    raw = pathlib.Path(path).read_bytes()
    try:
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        text = "\0"
    if "\0" in text:
        raise Refused("%s is not UTF-8 text: save it again as CSV UTF-8" % path)
    return text


def read_csv(path, need=()):
    """Rows as dicts. State columns are found in any case. A row with more cells than the header is marked as broken."""
    reader = csv.DictReader(io.StringIO(read_text(path), newline=""))
    names = {}
    for k in reader.fieldnames or []:
        low = k.strip().lower()
        names[k] = low if low in STATE else k.strip()
    missing = [n for n in need if n not in names.values()]
    rows = []
    for r in reader:
        row = {names[k]: (v or "").strip() for k, v in r.items() if k is not None}
        if r.get(None):
            row[BROKEN] = "line %d has more cells than the header" % reader.line_num
        rows.append(row)
    if not rows:
        raise NothingRead("%s has no rows" % path)
    if missing:
        raise Refused("%s has no column named %s" % (path, ", ".join(missing)))
    return rows


def entries(cell):
    """The emails in a cell, or its domain written as "@x.example". Empty when the cell is neither."""
    text = norm(cell)
    found = EMAIL.findall(text)
    if found:
        return found
    m = DOMAIN.fullmatch(text)
    return ["@" + m.group(1)] if m else []


def read_suppression(path):
    """Every entry of the list as {"value": ...}. Refuses a list it cannot read in full: it protects people."""
    text = read_text(path)
    first = text.lstrip().split("\n", 1)[0]
    delim = next((d for d in ",;\t" if d in first), ",")
    lines = [(i, [c.strip() for c in r]) for i, r in enumerate(csv.reader(io.StringIO(text, newline=""), delimiter=delim), 1)]
    lines = [(i, r) for i, r in lines if any(r)]
    if not lines:
        raise Refused("suppression list %s is empty. If nobody has opted out yet, add one line: @nobody.invalid" % path)
    cols = None
    if not any(entries(c) for c in lines[0][1]):
        head = [re.sub(r"[\s_-]+", " ", norm(c)) for c in lines[0][1]]
        for group in ENTRY_COLUMNS:
            cols = cols or [i for i, h in enumerate(head) if h in group]
        if not cols:
            raise Refused('suppression list %s has no column named "value" or "email" (found: %s)' % (
                path, ", ".join(lines[0][1])))
        lines = lines[1:]
    out = []
    for i, r in lines:
        cells = [r[c] for c in cols if c < len(r) and r[c]] if cols is not None else [c for c in r if "@" in c] or r[:1]
        for cell in cells or [""]:
            got = entries(cell)
            if not got:
                raise Refused("suppression list %s, row %d: %r is not an email or a domain" % (path, i, cell))
            out += [{"value": g} for g in got]
    if not out:
        raise Refused("suppression list %s has a header and no entries. If nobody has opted out yet, add one line: "
                      "@nobody.invalid" % path)
    return out


def guard_out(out, *inputs):
    for p in inputs:
        if p and pathlib.Path(out).resolve() == pathlib.Path(p).resolve():
            raise Refused("--out %s is an input file: choose another name" % out)
    if pathlib.Path(out).exists():  # also Plan.csv for plan.csv, on a disk where both are one file
        raise Refused("%s exists already and is not written over: choose a new name or folder" % out)


def guard(value):
    """A cell that a spreadsheet would run as a formula gets a quote in front. A time zone, a number, a - and @x.com stay."""
    plain = re.fullmatch(r"@[\w.-]+|[+-]\d{2}:\d{2}|[+-]?\d[\d .,()-]*|-", value)
    return "'" + value if value and value[0] in "=+-@\t\r" and not plain else value


def write_csv(path, rows, keys=None):
    keys = keys or (list(rows[0].keys()) if rows else ["empty"])
    rows = [{k: guard(v) if isinstance(v, str) else v for k, v in r.items()} for r in rows]
    with open(path, "x", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def norm(email):
    return re.sub(r"&(?:#0?39|#x27|apos);", "'", email.translate(INVISIBLE).strip().lower())


def stops(value):
    """True for a replied or bounced cell that says anything but no: a date or "booked a call" is a reply too."""
    return str(value or "").strip().lower() not in NO


def has_basis(row):
    return str(row.get("lawful_basis") or "").strip().lower() not in NO_BASIS


def step_of(row):
    """The step as a whole number, or None when it cannot be read. Blank is 0."""
    m = re.fullmatch(r"(\d+)(?:\.0+)?", str(row.get("step") or "0").strip())
    return int(m.group(1)) if m else None


def day_of(value):
    """The date of an ISO date or date and time, or None."""
    try:
        return dt.datetime.fromisoformat(str(value or "").strip()).date()
    except ValueError:
        return None


def domain(email):
    return norm(email).rsplit("@", 1)[-1] if "@" in email else ""


def is_live(config, live_flag):
    return live_flag and str(config.get("mode", "")).strip().lower() == "live"


def lint(config, templates):
    errs = []
    for key in ("postal_address", "unsubscribe", "company", "test_inbox"):
        if not str(config.get(key, "")).strip():
            errs.append("config: %s is empty" % key)
    senders = config.get("senders") or []
    if not senders:
        errs.append("config: no senders")
    for s in senders:
        for key in ("id", "name", "address"):
            if not str(s.get(key, "")).strip():
                errs.append("sender %s: %s is empty" % (s.get("id", "?"), key))
        if not isinstance(s.get("daily_cap"), int) or s.get("daily_cap") <= 0:
            errs.append("sender %s: daily_cap must be a whole number you set" % s.get("id", "?"))
    for key in ("per_domain_daily_cap", "batch_size"):
        if not isinstance(config.get(key), int) or config.get(key) <= 0:
            errs.append("config: %s must be a whole number you set" % key)
    win = config.get("window") or {}
    try:
        dt.time.fromisoformat(win.get("start", "")), dt.time.fromisoformat(win.get("end", ""))
    except ValueError:
        errs.append("config: window start and end must be HH:MM")
    if not win.get("days") or any(d not in DAYS for d in win.get("days", [])):
        errs.append("config: window days must be from %s" % ",".join(DAYS))
    seq = config.get("sequence") or []
    if not seq:
        errs.append("config: sequence is empty")
    elif [str(st.get("step")) for st in seq] != [str(i + 1) for i in range(len(seq))]:
        errs.append("config: sequence steps must be numbered 1, 2, 3 in order")
    for st in seq:
        if not isinstance(st.get("gap_days"), int) or st["gap_days"] < 0:
            errs.append("sequence step %s: gap_days must be a whole number you set" % st.get("step"))
        body = templates.get(str(st.get("step")))
        if not body:
            errs.append("templates: step %s has no template" % st.get("step"))
            continue
        text = " ".join(body.get("lines", [])) + " " + body.get("subject", "")
        for tok in REQUIRED_TOKENS:
            if "{%s}" % tok not in text:
                errs.append("template step %s: missing {%s}" % (st.get("step"), tok))
        if not body.get("subject", "").strip():
            errs.append("template step %s: empty subject" % st.get("step"))
    if str(config.get("mode", "test")).lower() not in ("test", "live"):
        errs.append("config: mode must be test or live (anything else is treated as test)")
    return errs


def merge_copies(rows):
    """One row per address: the one with the most progress, with a reply or bounce noted on any copy and the last date."""
    best = {}
    for r in rows:
        key = norm(r.get("email", ""))
        if not key:
            continue
        if r.get(BROKEN):
            raise Refused(r[BROKEN])
        if step_of(r) is None:
            raise Refused("step %r of %s is not a whole number" % (r.get("step"), key))
        cur = best.get(key)
        if cur is None:
            best[key] = dict(r, email=key)
            continue
        new = dict(r if step_of(r) > step_of(cur) else cur, email=key)
        for flag in ("replied", "bounced"):
            said = next((x.get(flag) for x in (cur, r) if stops(x.get(flag))), None)
            if said:
                new[flag] = said
        days = [x["last_sent"] for x in (cur, r) if day_of(x.get("last_sent"))]
        if days:
            new["last_sent"] = max(days, key=day_of)
        best[key] = new
    return best


def dedupe(rows):
    best = merge_copies(rows)
    return list(best.values()), sum(1 for r in rows if norm(r.get("email", ""))) - len(best)


def supp_set(rows):
    out = set()
    for r in rows:
        got = entries(r.get("value") or "")
        if not got:
            raise Refused("suppression entry %r is not an email or a domain" % (r.get("value"),))
        out.update(got)
    return out


def is_suppressed(email, supp):
    e = norm(email)
    return e in supp or ("@" + domain(e)) in supp


def check_suppression(prospects, supp_rows):
    supp = supp_set(supp_rows)
    hits = []
    for p in prospects:
        if is_suppressed(p.get("email", ""), supp):
            hits.append(dict(p, reason="suppressed"))
        elif p.get(BROKEN):
            hits.append(dict(p, reason=p[BROKEN]))
        elif not EMAIL.fullmatch(norm(p.get("email", ""))):
            hits.append(dict(p, reason="not an email address"))
        elif not has_basis(p):
            hits.append(dict(p, reason="no lawful basis"))
    return hits


def assemble(template, prospect, sender, config):
    """Return (subject, body) or raise Refused with the reason."""
    fields = dict(prospect)
    fields.update(sender_name=sender["name"], sender_address=sender["address"], company=config["company"],
                  postal_address=config["postal_address"], unsubscribe=config["unsubscribe"])
    ours = OUR_FIELDS

    def one_line(names):  # a line break in a name could become a header such as Bcc in the sending tool
        for n in names:
            if n not in ours and len(str(fields[n]).splitlines()) > 1:
                raise Refused("a line break in %s" % n)
    out = []
    for raw in template.get("lines", []):
        required = raw.startswith("!")
        line = raw[1:] if required else raw
        names = TOKEN.findall(line)
        if any(not str(fields.get(n, "")).strip() for n in names):
            if required:
                raise Refused("required line has a blank field")
            continue
        one_line(names)
        out.append(TOKEN.sub(lambda m: str(fields[m.group(1)]), line))
    subject_names = TOKEN.findall(template.get("subject", ""))
    if any(not str(fields.get(n, "")).strip() for n in subject_names):
        raise Refused("subject has a blank field")
    one_line(subject_names)
    subject = TOKEN.sub(lambda m: str(fields[m.group(1)]), template["subject"])
    body = "\n".join(out)
    if LEFTOVER.search(body) or LEFTOVER.search(subject):
        raise Refused("placeholder left in the text")
    if config["unsubscribe"] not in body or config["postal_address"] not in body:
        raise Refused("unsubscribe or postal address missing from the body")
    return subject, body


def local_ok(now_utc, offset, window):
    m = re.fullmatch(r"([+-])(\d{2}):(\d{2})", offset or "")
    if not m:
        return False, "no time zone offset"
    delta = dt.timedelta(hours=int(m.group(2)), minutes=int(m.group(3)))
    local = now_utc + (delta if m.group(1) == "+" else -delta)
    if DAYS[local.weekday()] not in window["days"]:
        return False, "not a working day locally"
    start, end = dt.time.fromisoformat(window["start"]), dt.time.fromisoformat(window["end"])
    if not (start <= local.time() < end):
        return False, "outside the local send window"
    return True, ""


def plan(config, templates, prospects, supp_rows, now_utc, live_flag=False):
    if config.get("kill_switch"):
        raise Refused("kill switch is on: nothing is planned")
    errs = lint(config, templates)
    if errs:
        raise Refused("lint failed: " + "; ".join(errs))
    if live_flag and not is_live(config, live_flag):
        raise Refused("--live was passed but the config mode is not live")
    live = is_live(config, live_flag)
    supp = supp_set(supp_rows)
    senders = {s["id"]: s for s in config["senders"]}
    steps = {int(s["step"]): s for s in config["sequence"]}
    last_step = max(steps)
    if now_utc.tzinfo:
        now_utc = now_utc.astimezone(dt.timezone.utc).replace(tzinfo=None)
    today = now_utc.date()
    groups = {}
    for i, p in enumerate(prospects):
        groups.setdefault(norm(p.get("email", "")), []).append(i)
    sent_by_sender, sent_by_domain = {}, {}
    for p in prospects:  # sends already made today count against the caps
        if day_of(p.get("last_sent")) == today:
            sent_by_sender[p.get("owner")] = sent_by_sender.get(p.get("owner"), 0) + 1
            dom = domain(p.get("email", ""))
            sent_by_domain[dom] = sent_by_domain.get(dom, 0) + 1
    rows, skipped = [], []

    def skip(p, why):
        skipped.append({"prospect_id": p.get("prospect_id", ""), "email": p.get("email", ""), "reason": why})

    for i, p in enumerate(prospects):
        email = norm(p.get("email", ""))  # what is checked is what goes into the plan
        if is_suppressed(email, supp):
            skip(p, "suppressed")
            continue
        if p.get(BROKEN):
            skip(p, p[BROKEN])
            continue
        if not EMAIL.fullmatch(norm(email)):
            skip(p, "not an email address")
            continue
        if not has_basis(p):
            skip(p, "no lawful basis")
            continue
        copies = [prospects[j] for j in groups[norm(email)]]
        halted = next((f for f in ("replied", "bounced") if any(stops(c.get(f)) for c in copies)), None)
        if halted:
            said = next(c[halted] for c in copies if stops(c.get(halted)))
            skip(p, "%s: sequence stopped%s" % (halted, "" if said.lower() in YES else " (the column says %r)" % said))
            continue
        done = step_of(p)
        if done is None or any(step_of(c) is None for c in copies):
            skip(p, "step is not a whole number")
            continue
        if i != max(groups[norm(email)], key=lambda j: (step_of(prospects[j]), -j)):
            skip(p, "duplicate of another row with the same address")
            continue
        nxt = done + 1
        if nxt > last_step:
            skip(p, "sequence finished")
            continue
        dates = [c["last_sent"] for c in copies if c.get("last_sent")]
        if any(day_of(d) is None for d in dates):
            skip(p, "last send date cannot be read (write it as YYYY-MM-DD)")
            continue
        if done and not dates:
            skip(p, "last send date missing")
            continue
        if dates and not done:
            skip(p, "a last send date but step 0: set the step")
            continue
        if done:
            due = max(day_of(d) for d in dates) + dt.timedelta(days=steps[nxt]["gap_days"])
            if now_utc.date() < due:
                skip(p, "gap not reached")
                continue
        sender = senders.get(p.get("owner"))
        if not sender:
            skip(p, "no known sender")
            continue
        ok, why = local_ok(now_utc, p.get("tz_offset"), config["window"])
        if not ok:
            skip(p, why)
            continue
        if sent_by_sender.get(sender["id"], 0) >= sender["daily_cap"]:
            skip(p, "sender cap reached")
            continue
        dom = domain(email)
        if sent_by_domain.get(dom, 0) >= config["per_domain_daily_cap"]:
            skip(p, "domain cap reached")
            continue
        if len(rows) >= config["batch_size"]:
            skip(p, "batch full")
            continue
        try:
            subject, body = assemble(templates[str(nxt)], p, sender, config)
        except Refused as exc:
            skip(p, str(exc))
            continue
        sent_by_sender[sender["id"]] = sent_by_sender.get(sender["id"], 0) + 1
        sent_by_domain[dom] = sent_by_domain.get(dom, 0) + 1
        rows.append({"prospect_id": p.get("prospect_id", ""), "sender": sender["id"], "from": sender["address"],
                     "step": nxt, "mode": "live" if live else "test",
                     "to": email if live else config["test_inbox"], "intended_to": email,
                     "subject": subject, "body": body})
    return rows, skipped


# Self-setup: project facts from .crew/ (a flag you type wins, then the saved key, then the built-in default).
CREW_SLUG = "outbound-automation-engineer-agent"
CREW_KEYS = {'suppression_file': ('--suppression', None), 'outbound_config': ('--config', None), 'templates_file': ('--templates', None)}


def _read_crew_keys(path):
    """Read `key: value` lines above the first `## ` heading of a .crew/ file. Missing file: no keys."""
    import re as _re
    keys = {}
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return keys
    for line in text.splitlines():
        if line.startswith("## "):
            break
        m = _re.match(r"^\s*(?:[-*]\s+)?([A-Za-z0-9_]+):\s*(.+?)\s*$", line)
        if m:
            keys[m.group(1).lower()] = m.group(2)
    return keys


def _with_crew_profile(argv):
    """Take out --profile PATH (default .crew/profile.md) and fill flags the user did not type from the saved keys."""
    import os as _os
    path, rest, i = _os.path.join(".crew", "profile.md"), [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--profile" and i + 1 < len(argv):
            path, i = argv[i + 1], i + 2
            continue
        if a.startswith("--profile="):
            path, i = a.split("=", 1)[1], i + 1
            continue
        rest.append(a)
        i += 1
    keys = _read_crew_keys(path)
    keys.update(_read_crew_keys(_os.path.join(_os.path.dirname(path) or ".", CREW_SLUG + ".md")))
    for key, (flag, sub) in CREW_KEYS.items():
        subs = (sub,) if isinstance(sub, str) else tuple(sub or ())
        if key not in keys or (subs and not any(x in rest for x in subs)) or "-h" in rest or "--help" in rest:
            continue
        if any(len(x) > 2 and flag.startswith(x.split("=")[0]) for x in rest):
            continue
        rest += [flag, keys[key]]
    return rest


def main(argv=None):
    argv = _with_crew_profile(sys.argv[1:] if argv is None else list(argv))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["lint", "dedupe", "check-suppression", "plan"])
    for f in ("config", "templates", "prospects", "suppression", "now", "out"):
        ap.add_argument("--" + f)
    ap.add_argument("--live", action="store_true", help="plan for live sending (config mode must also be live)")
    a = ap.parse_args(argv)
    load = lambda p: json.loads(read_text(p))
    need = {"lint": ("config", "templates"), "dedupe": ("prospects", "out"),
            "check-suppression": ("prospects", "suppression", "out")}.get(a.cmd, ("config", "templates", "prospects"))
    absent = [f for f in need if not getattr(a, f)]
    if absent:
        print("%s needs %s" % (a.cmd, ", ".join("--" + f for f in absent)), file=sys.stderr)
        return 2
    try:
        if a.cmd == "lint":
            errs = lint(load(a.config), load(a.templates))
            print("\n".join(errs) if errs else "lint clean")
            return 1 if errs else 0
        if a.cmd == "dedupe":
            guard_out(a.out, a.prospects)
            source = read_csv(a.prospects, ("email",))
            rows, merged = dedupe(source)
            write_csv(a.out, rows, [k for k in source[0] if k != BROKEN])
            dropped = len(source) - len(rows) - merged
            print("kept %d, merged %d%s" % (len(rows), merged, ", dropped %d with no email" % dropped if dropped else ""))
            return 0
        if a.cmd == "check-suppression":
            guard_out(a.out, a.prospects, a.suppression)
            prospects, supp = read_csv(a.prospects, ("email", "lawful_basis")), read_suppression(a.suppression)
            hits = check_suppression(prospects, supp)
            write_csv(a.out, hits, [k for k in prospects[0] if k != BROKEN] + ["reason"] if hits else None)
            print("removed %d" % len(hits))
            print("checked %d prospects against %d suppression entries" % (len(prospects), len(supp)), file=sys.stderr)
            return 0
        if not (a.now and a.out and a.suppression):
            print("plan needs --now, --out and --suppression", file=sys.stderr)
            return 2
        try:
            now = dt.datetime.fromisoformat(a.now)
        except ValueError:
            raise Refused("--now %s is not a date and time like 2027-01-04T10:45" % a.now)
        out = pathlib.Path(a.out)
        for name in ("plan.csv", "skipped.csv"):
            guard_out(out / name, a.prospects, a.suppression)
        prospects = read_csv(a.prospects, ("email", "lawful_basis", "step", "last_sent", "replied", "bounced"))
        supp = read_suppression(a.suppression)
        templates = load(a.templates)
        rows, skipped = plan(load(a.config), templates, prospects, supp, now, a.live)
        out.mkdir(parents=True, exist_ok=True)
        write_csv(out / "plan.csv", rows, ["prospect_id", "sender", "from", "step", "mode", "to", "intended_to",
                                           "subject", "body"])
        write_csv(out / "skipped.csv", skipped, ["prospect_id", "email", "reason"])
        print("planned %d (%s mode), skipped %d. Nothing was sent." % (
            len(rows), rows[0]["mode"] if rows else ("live" if a.live else "test"), len(skipped)))
        print("checked %d prospects against %d suppression entries" % (len(prospects), len(supp)), file=sys.stderr)
        used = {n for t in templates.values() for n in TOKEN.findall(" ".join([t.get("subject", ""), *t.get("lines", [])]))}
        for name in sorted(used - set(OUR_FIELDS) - set(prospects[0])):
            print("note: no column of the prospects is named %s, so each line with {%s} was left out or the row was skipped" % (name, name), file=sys.stderr)
        return 0
    except Refused as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 3
    except (NothingRead, OSError, ValueError, csv.Error) as exc:
        print("nothing done, a file could not be read: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
