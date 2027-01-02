#!/usr/bin/env python3
"""Who said no in one place and still gets mail from another? Lays the exports of all your tools side by side.

  who_said_no.py newsletter.csv sales-tool.csv crm.csv --suppression suppression.csv
  who_said_no.py exports/*.csv --suppression suppression.csv --out checked/

Give it every list you send from: the newsletter, the sales tool, the CRM, the sheet for the mail merge. A person counts as "no" when
  - a file is named so (unsubscribed.csv, cleaned.csv, bounced.csv, blocked.csv, complaints.csv), or
  - a column says so (Unsubscribed = yes or a date, Status = Bounced, Subscribed = no, Opt out, Blocklisted), or
  - the address or its whole domain is on your suppression list.
LEAK: this person said no and is still open in another file. LOOK: a status this script does not know. It never guesses: you say what it means
with --no "WORD" or --open "WORD".

--out writes, into a new folder: suppression.csv (the old list and everybody new, nobody is ever taken off), one remove-from-<file>.csv for each
tool and said-no.csv with the reason for each address. With --prospects it writes that file too, with replied and bounced filled in.
Addresses are shortened on the screen. No network, nothing is sent, no input is changed. Standard library only.

It does not see: a no by phone, in a chat or in a mailbox, a second address with another name and a tool you gave no export of.
Exit 0 nobody who said no is open elsewhere, 1 LEAK, 2 nothing was checked, 3 no LEAK so far but a status or an address is not known.
"""
import argparse
import csv
import io
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from send_plan import EMAIL, NothingRead, Refused, guard, norm, read_suppression, read_text  # noqa: E402

NAMED_NO = re.compile(r"unsub|opt.?out|cleaned|bounce|block(ed|list)|complain|suppress|do.?not|\bdnc\b|spam|removed", re.I)
NO_FLAG = re.compile(r"\b(unsub\w*|opt(ed)? ?out\w*|block ?list\w*|black ?list\w*|suppress\w*|complain\w*|spam|do not (contact|email|mail)|dnc|clean(ed)?|(hard )?bounced?)\b")
YES_FLAG = re.compile(r"\b(subscribed|opt(ed)? ?in|marketing consent|email consent|accepts? (email )?marketing|can email|consent|permission|newsletter|mailing list)\b")
STATUS = re.compile(r"\bstatus\b|\bstate\b|\bstage\b|\binterest\b|\boutcome\b|\bresult\b|\bdisposition\b")
NO_WORD = re.compile(r"\b(un ?sub\w*|opt(ed)? ?out|bounced?|hard bounce\w*|complain\w*|complaint|spam|block(ed)?|block ?listed|black ?listed|suppressed|cleaned|invalid|do not (contact|email|mail)|dnc|not interested|removed?)\b")
STOP_TEXT = re.compile(r"\b(un ?subscrib\w*|opt(ed|s)? ?out|do not (contact|email|mail|write)|remove (me|him|her|them)|take (me|him|her|them) off|no more (mail|email)s?|complain\w*)\b")
SOFT = re.compile(r"\bsoft bounce")
OPEN_WORD = re.compile(r"^(active|subscribed|contacted|in progress|running|scheduled|queued|pending|new|open|lead|customer|sent|delivered|opened|clicked|completed?|finished|paused|not (yet )?contacted|interested|positive|"
                       r"replied|meeting (booked|completed)|won|lost|out of office|soft bounced?|valid|verified|ok)$")
REPLIED = re.compile(r"\b(replied|reply|responded|interested|not interested|meeting)\b")
OURS = re.compile(r"\b(from|sender|owner|sent by|assigned|manager|rep)\b")  # a column with our own people
TRUE = {"y", "yes", "true", "1", "x", "on", "✓"}
FALSE = {"", "n", "no", "false", "0", "-", "off", "never", "none", "null", "n/a"}


def words(text):
    return " ".join(re.sub(r"[^a-z0-9/✓-]+", " ", norm(re.sub(r"([a-z])([A-Z])", r"\1 \2", str(text)))).replace("-", " ").split()) or norm(text)


def person(address):
    """One key for the plain and the plus address of one person. Dots do not count at gmail."""
    name, _, host = norm(address).rpartition("@")
    name = name.split("+", 1)[0] or name
    if host in ("gmail.com", "googlemail.com"):
        name, host = name.replace(".", ""), "gmail.com"
    return name + "@" + host


def short(address):
    name, _, host = address.rpartition("@")
    return (name[:1] or "") + "***@" + host


def seen(cell):
    """What a cell says, for the screen: one line, addresses in it shortened, no hidden characters."""
    text = EMAIL.sub(lambda m: short(m.group()), " ".join(cell[:300].split()))
    return "".join(c for c in text if c.isprintable())[:30]


def table(path):
    text = read_text(path)
    first = text.lstrip().split("\n", 1)[0]
    rows = [r for r in csv.reader(io.StringIO(text, newline=""), delimiter=max(",;\t", key=first.count)) if any(c.strip() for c in r)]
    if not rows:
        raise NothingRead(f"{path} is empty")
    head = [words(h) for h in rows[0]]
    if any(EMAIL.fullmatch(norm(c)) for c in rows[0]):
        head, body = [f"column {i + 1}" for i in range(len(rows[0]))], rows
    else:
        body = rows[1:]
    score = [sum(1 for r in body if i < len(r) and EMAIL.fullmatch(norm(r[i]))) for i in range(len(head))]
    named = [i for i, h in enumerate(head) if score[i] and re.search(r"\be ?mail\b", h) and not re.search(r"\b(from|sender|owner|sent by|assigned)\b", h)]
    at = max(named or range(len(head)), key=lambda i: score[i], default=None)
    if at is None or not score[at]:
        raise Refused(f"{path} has no column with mail addresses")
    return head, body, at


def more_columns(head, body, at):
    """(columns with another address of the same person, columns with addresses nobody can place)"""
    full = [i for i in range(len(head)) if i != at and any(i < len(r) and "@" in r[i] and EMAIL.search(norm(r[i])) for r in body)]
    same = [i for i in full if re.search(r"\bmails?\d?\b", head[i].replace("email", "mail")) and re.search(r"\b(personal|private|home|work|business|second\w*|other|alternat\w*|additional|(mail)?[2-9])\b", head[i].replace("email", "mail"))
            and not OURS.search(head[i])]
    return same, [i for i in full if i not in same]


def judge(name, head, row, no_words, open_words):
    """('no' | 'open' | 'look', reason, replied, bounced) for one row."""
    if NAMED_NO.search(re.sub(r"[_-]+", " ", pathlib.Path(name).stem)):
        return "no", "the file is named so", False, "bounce" in name.lower() or "clean" in name.lower()
    look, replied, bounced, no = None, False, False, None
    for h, v in zip(head, row):
        raw, w = v.strip(), words(v)
        h = re.sub(r"\b(e ?)?mail address\b", "mail", h)  # the status of a mail address, not of a street address
        unclear = re.search(r"\b(count|reason|lists?)\b", h)
        if NO_FLAG.search(h) and not STATUS.search(h) and not re.search(r"\b(rate|link|url|soft|id)\b", h):
            if w in FALSE or w in ("subscribed", "active"):
                continue
            if unclear and not (w in TRUE and "list" in h):  # a count, a reason or the name of a list: something is there, so ask
                look = look or f"{h} = {seen(raw)}"
            elif w in TRUE or re.search(r"\d{4}|\d{1,2}[/.]\d{1,2}", raw) or NO_WORD.search(w):
                no, bounced = no or f"{h} = {seen(raw)}", bounced or "bounce" in h or "clean" in h
            else:
                look = look or f"{h} = {seen(raw)}"
        elif YES_FLAG.search(h) and (not STATUS.search(h) or w in FALSE - {"", "-"}):
            if w in FALSE - {""} or NO_WORD.search(w) or re.search(r"\b(withdrawn|revoked|declined|refused|denied|expired)\b", w):
                no = no or f"{h} = {seen(raw)}"
            elif w and w not in TRUE and w not in ("subscribed", "granted", "given", "active", "opted in", "double opt in", "opt in") and not re.search(r"\d{4}", raw) and w not in open_words:
                look = look or f"{h} = {seen(raw)}"
        elif re.fullmatch(r"(has )?(replied|responded)( at| date)?|repl(y|ies)( date| count)?", h):
            replied = replied or w not in FALSE
        elif STATUS.search(h) and not re.search(r"\b(verification|deal|address|country|us|billing|payment|order)\b", h) and w not in FALSE:
            if w in no_words or (NO_WORD.search(w) and not SOFT.search(w) and w not in open_words):
                no, bounced = no or f"{h} = {seen(raw)}", bounced or "bounce" in w
            elif not (OPEN_WORD.match(w) or w in open_words):
                look = look or f"{h} = {seen(raw)}"
            replied = replied or bool(REPLIED.search(w)) and w not in ("not replied", "no reply")
        elif STOP_TEXT.search(w):
            if re.search(r"\b(tags?|labels?|lists?|segments?|groups?)\b", h):
                no = no or f"{h} = {seen(raw)}"
            else:
                look = look or f"{h} speaks of a no"
    if no:
        return "no", no, replied, bounced
    return ("look", look, replied, bounced) if look else ("open", "", replied, bounced)


def save(path, head, rows):
    with open(path, "x", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows([[guard(str(c)) for c in r] for r in rows])


def main(argv=None):
    ap = argparse.ArgumentParser(description="Who said no in one place and still gets mail from another?")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--suppression", help="your list of people who are never written to")
    ap.add_argument("--no", action="append", default=[], dest="no_words", metavar="WORD", help="this status means no")
    ap.add_argument("--open", action="append", default=[], dest="open_words", metavar="WORD", help="this status means that mail may go on")
    ap.add_argument("--out", help="a new folder for the results")
    ap.add_argument("--prospects", help="prospect table of send_plan.py, written again into --out with replied and bounced filled in")
    a = ap.parse_args(argv)
    writing = False
    try:
        if a.prospects and not a.out:
            raise Refused("--prospects needs --out")
        out = pathlib.Path(a.out) if a.out else None
        if out and out.exists() and any(out.iterdir()):
            raise Refused(f"{out} is not empty: name a new folder")
        names = [pathlib.Path(f).name for f in a.files]
        if len(set(names)) < len(names):
            raise Refused("two files have one name: rename one, the results are named after them")
        stems = [pathlib.Path(n).stem.casefold() for n in names]
        if out and len(set(stems)) < len(stems):
            raise Refused("two files have one name apart from the ending: rename one, the results are named after them")
        table_of_prospects = table(a.prospects) if a.prospects else None  # before anything is written
        for col in ("replied", "bounced") if a.prospects else ():
            if col not in table_of_prospects[0]:
                raise Refused(f"{a.prospects} has no column {col}")
        listed = [e["value"] for e in read_suppression(a.suppression)] if a.suppression else []
        domains = {e[1:] for e in listed if e.startswith("@")}
        said, open_in, unread, replied, bounced, looks, aside = {}, {}, [], set(), set(), {}, {}
        for e in listed:
            if not e.startswith("@"):
                said.setdefault(person(e), (e, "your suppression list", ""))
        nos, opens = {words(w) for w in a.no_words}, {words(w) for w in a.open_words}
        for path, name in zip(a.files, names):
            head, rows, at = table(path)
            same, strange = more_columns(head, rows, at)
            n = dict.fromkeys(("no", "open", "look"), 0)
            for i, r in enumerate(rows, 2):
                mail = norm(r[at]) if at < len(r) else ""
                if not EMAIL.fullmatch(mail) or len(r) > len(head):
                    unread.append(f"{name} row {i}")
                    continue
                kind, why, rep, bou = judge(name, head, r, nos, opens)
                n[kind] += 1
                for c in strange if kind != "no" else ():
                    for m in EMAIL.findall(norm(r[c])) if c < len(r) and not OURS.search(head[c]) else ():
                        aside.setdefault((person(m), name, head[c]), m)
                for mail in [mail] + [m for c in same for m in EMAIL.findall(norm(r[c]) if c < len(r) else "")]:
                    key = person(mail)
                    replied |= {key} if rep else set()
                    bounced |= {key} if bou and mail == norm(r[at]) else set()  # which address bounced is known for the first one only
                    if kind == "no":
                        said.setdefault(key, (mail, name, why))
                    else:
                        open_in.setdefault(key, {}).setdefault(name, mail)
                        if kind == "look":
                            looks.setdefault(f"{name}: {why}", set()).add(key)
            print(f"{name}: {len(rows)} rows, {n['no']} said no or bounced, {n['open'] + n['look']} open")
            for c in strange:
                print(f"NOTE  {name}: the addresses in column {seen(head[c])} were not read. If they belong to the same people, give that column in a file of its own")
        for key, where in open_in.items():
            host = key.rpartition("@")[2]
            if key not in said and host in domains:
                said[key] = (next(iter(where.values())), "your suppression list", "the whole domain @" + host)
        leaks = {k: open_in[k] for k in said if k in open_in}
        print(f"\n{len(said)} said no or bounced. {len(leaks)} of them are still open somewhere:")
        for k, where in list(leaks.items())[:20]:
            mail, src, why = said[k]
            print(f"LEAK  {short(mail)} said no in {src}" + (f" ({why})" if why else "") + f", still open in {', '.join(where)}")
        if len(leaks) > 20:
            print(f"      and {len(leaks) - 20} more" + ("" if out else ": use --out to get all"))
        for text, keys in sorted(looks.items()):
            left = len(keys - set(said))
            if left:
                print(f"LOOK  {left} with {text}: does that mean no? Say it with --no or --open")
        apart = [(short(m), name, h) for (k, name, h), m in aside.items() if k in said or k.rpartition("@")[2] in domains]
        for mail, name, h in apart[:20]:
            print(f"LOOK  {mail} said no and stands in column {seen(h)} of {name}: is that the same person?")
        if len(apart) > 20:
            print(f"LOOK  {len(apart) - 20} more such addresses")
        for u in unread[:5]:
            print(f"NOT READ  {u}: no address or too many cells")
        if len(unread) > 5:
            print(f"NOT READ  {len(unread) - 5} more rows")
        if not a.suppression:
            print("You gave no suppression list. One list for all tools is the repair: --out writes the first one.")
        # Every spelling that is open goes on the list too: send_plan.py compares whole addresses.
        new = [m for k, v in said.items() for m in ([v[0]] if v[1] != "your suppression list" else []) + list(open_in.get(k, {}).values())]
        new = [m for m in dict.fromkeys(new) if m not in listed]
        if out:
            writing = True
            out.mkdir(parents=True, exist_ok=True)
            save(out / "suppression.csv", ["value"], [[v] for v in dict.fromkeys(listed + new)] or [["@nobody.invalid"]])
            save(out / "said-no.csv", ["email", "said_no_in", "how", "still_open_in"], [[*said[k], "; ".join(open_in.get(k, {}))] for k in said])
            for name in names:
                hit = [[w[name]] for w in leaks.values() if name in w]
                if hit:
                    save(out / f"remove-from-{pathlib.Path(name).stem}.csv", ["email"], hit)
            if a.prospects:
                head, rows, at = table_of_prospects
                for r in rows:
                    r += [""] * (len(head) - len(r))
                    k = person(r[at])
                    for col, keys in (("replied", replied), ("bounced", bounced)):
                        if k in keys:
                            r[head.index(col)] = "y"
                save(out / "prospects.csv", [h.replace(" ", "_") for h in head], rows)
            print(f"\nWritten to {out}: suppression.csv ({len(set(listed + new))} entries, {len(set(new))} new), said-no.csv and a list for each tool with a LEAK.")
        return 1 if leaks else 3 if any(k - set(said) for k in looks.values()) or unread or apart else 0
    except (Refused, NothingRead, OSError, csv.Error) as e:
        print(f"who_said_no: {'checked, but the results are not complete in ' + a.out if writing else 'nothing was checked'}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
