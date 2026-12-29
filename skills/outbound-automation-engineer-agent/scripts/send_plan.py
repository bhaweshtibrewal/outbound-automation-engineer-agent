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
suppression.csv column: value (an email or "@domain").
--now is UTC. Each prospect's window is checked in their own local time.
"""
import argparse
import csv
import datetime as dt
import json
import pathlib
import re
import sys

TOKEN = re.compile(r"\{([a-z_][a-z0-9_]*)\}")
LEFTOVER = re.compile(r"\{[^}]*\}|\[[A-Z_ ]+\]|TODO|XXX")
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
REQUIRED_TOKENS = ("unsubscribe", "postal_address", "sender_name")
YES = {"y", "yes", "true", "1"}


class Refused(Exception):
    pass


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return [{k.strip(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(fh)]


def write_csv(path, rows, keys=None):
    keys = keys or (list(rows[0].keys()) if rows else ["empty"])
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def norm(email):
    return email.strip().lower()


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


def dedupe(rows):
    best = {}
    for r in rows:
        key = norm(r.get("email", ""))
        if not key:
            continue
        cur = best.get(key)
        if cur is None or int(r.get("step") or 0) > int(cur.get("step") or 0):
            best[key] = dict(r, email=key)
    return list(best.values()), len(rows) - len(best)


def supp_set(rows):
    return {norm(r.get("value", "")) for r in rows if r.get("value")}


def is_suppressed(email, supp):
    e = norm(email)
    return e in supp or ("@" + domain(e)) in supp


def check_suppression(prospects, supp_rows):
    supp = supp_set(supp_rows)
    hits = []
    for p in prospects:
        if is_suppressed(p.get("email", ""), supp):
            hits.append(dict(p, reason="suppressed"))
        elif not p.get("lawful_basis"):
            hits.append(dict(p, reason="no lawful basis"))
    return hits


def assemble(template, prospect, sender, config):
    """Return (subject, body) or raise Refused with the reason."""
    fields = dict(prospect)
    fields.update(sender_name=sender["name"], sender_address=sender["address"], company=config["company"],
                  postal_address=config["postal_address"], unsubscribe=config["unsubscribe"])
    out = []
    for raw in template.get("lines", []):
        required = raw.startswith("!")
        line = raw[1:] if required else raw
        names = TOKEN.findall(line)
        if any(not str(fields.get(n, "")).strip() for n in names):
            if required:
                raise Refused("required line has a blank field")
            continue
        out.append(TOKEN.sub(lambda m: str(fields[m.group(1)]), line))
    subject_names = TOKEN.findall(template.get("subject", ""))
    if any(not str(fields.get(n, "")).strip() for n in subject_names):
        raise Refused("subject has a blank field")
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
    today = now_utc.date().isoformat()
    sent_by_sender, sent_by_domain = {}, {}
    for p in prospects:  # sends already made today count against the caps
        if p.get("last_sent") == today:
            sent_by_sender[p.get("owner")] = sent_by_sender.get(p.get("owner"), 0) + 1
            sent_by_domain[domain(p["email"])] = sent_by_domain.get(domain(p["email"]), 0) + 1
    rows, skipped = [], []

    def skip(p, why):
        skipped.append({"prospect_id": p.get("prospect_id", ""), "email": p.get("email", ""), "reason": why})

    for p in prospects:
        email = p.get("email", "")
        if is_suppressed(email, supp):
            skip(p, "suppressed")
            continue
        if not p.get("lawful_basis"):
            skip(p, "no lawful basis")
            continue
        if p.get("replied", "").lower() in YES:
            skip(p, "replied: sequence stopped")
            continue
        if p.get("bounced", "").lower() in YES:
            skip(p, "bounced: sequence stopped")
            continue
        done = int(p.get("step") or 0)
        nxt = done + 1
        if nxt > last_step:
            skip(p, "sequence finished")
            continue
        if done and p.get("last_sent"):
            due = dt.date.fromisoformat(p["last_sent"]) + dt.timedelta(days=steps[nxt]["gap_days"])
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
        if any(x == flag or x.startswith(flag + "=") for x in rest):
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
    load = lambda p: json.loads(pathlib.Path(p).read_text(encoding="utf-8"))
    try:
        if a.cmd == "lint":
            errs = lint(load(a.config), load(a.templates))
            print("\n".join(errs) if errs else "lint clean")
            return 1 if errs else 0
        if a.cmd == "dedupe":
            rows, merged = dedupe(read_csv(a.prospects))
            write_csv(a.out, rows)
            print("kept %d, merged %d" % (len(rows), merged))
            return 0
        if a.cmd == "check-suppression":
            hits = check_suppression(read_csv(a.prospects), read_csv(a.suppression))
            write_csv(a.out, hits)
            print("removed %d" % len(hits))
            return 0
        if not (a.now and a.out and a.suppression):
            print("plan needs --now, --out and --suppression (an empty list file is fine)", file=sys.stderr)
            return 2
        rows, skipped = plan(load(a.config), load(a.templates), read_csv(a.prospects), read_csv(a.suppression),
                             dt.datetime.fromisoformat(a.now), a.live)
        out = pathlib.Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        write_csv(out / "plan.csv", rows, ["prospect_id", "sender", "from", "step", "mode", "to", "intended_to",
                                           "subject", "body"])
        write_csv(out / "skipped.csv", skipped, ["prospect_id", "email", "reason"])
        print("planned %d (%s mode), skipped %d. Nothing was sent." % (
            len(rows), rows[0]["mode"] if rows else ("live" if a.live else "test"), len(skipped)))
        return 0
    except Refused as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
