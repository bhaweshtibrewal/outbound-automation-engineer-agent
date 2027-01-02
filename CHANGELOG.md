# Changelog

All notable changes to Outbound Automation Engineer Agent are listed here. Versions follow semantic versioning.

## v0.5.6

**Is there an address with an apostrophe on your suppression list, such as o'brien? Run both scripts again. The list was read as brien, so the wrong person was protected.**

- Fixed: an address with an apostrophe is read whole now, in `send_plan.py` and in `who_said_no.py`. The straight and the curly apostrophe count as one. Before, `send_plan.py` skipped such a prospect as "not an email address".
- The plan now holds each address in the clean form that was checked: lower case, no invisible characters.
- Fixed: two addresses in one cell of a second mail column were passed over without a word. Each one counts now.
- Fixed: a second column named `Email2` was not taken as an address of the same person.
- Fixed: an address on your suppression list that stands in a column this script cannot place, such as Contact, ended with exit code 0. It comes back as LOOK with exit code 3 now.
- Fixed: two addresses with only a `|` between them were read as one wrong address.

## v0.5.5

- Fixed: a saved answer from `.crew/` won over an option that you typed in its short form. Typing the start of an option now counts the same as typing it in full.

## v0.5.4

**Run `who_said_no.py` again on your last exports if a tool has a column such as Block list, Opt-in status, Email address status or Bounce reason. People who said no there were counted as open.**

- Fixed: yes in a column named Block list, Suppression list or Do not email list was read as open. It is a no now.
- Fixed: No or False in a column such as Opt-in status or Marketing consent status was passed over. It is a no now.
- Fixed: Bounced, Cleaned or Invalid in a column named Email address status was passed over.
- Fixed: a bounce reason, an unsubscribe reason, a bounce count or the name of a list somebody left was passed over. It comes back as LOOK now and you say what it means.
- Fixed: only one mail column of a file was read. A no now counts for a second address in the same row too, such as Personal email. Other columns with addresses are named in a note.
- Fixed: when a template uses a field that no column has, `send_plan.py plan` left the line out of every mail without a word. A note names the field now.

## v0.5.3

- The public text no longer names specific AI tools: it says any AI assistant or agent.
- The checks on GitHub also run on Python 3.9, the Python that comes with a Mac.

## v0.5.2

- The page has a new title: "Outbound Automation Engineer: stop mailing people who already said no". What it runs in stands in the first line under it.
- New part "Make this agent better": how to report a wrong answer or change the text in the browser, without a terminal.
- `tools/check_repo.py` is the crew's current copy.

## v0.5.1

- Fixed: `send_plan.py dedupe --out` and `check-suppression --out` wrote over any file with that name, also over your list of people who said no. On a Mac or Windows disk `P.csv` even replaced its own input `p.csv`. **`--out` must be new now, for `plan` too: a second plan needs its own folder.** If a job runs these commands with one fixed name, put the date into the name.
- Fixed: a line break in a prospect's name went into the subject, where a sending tool could read it as an extra header such as `Bcc:`. That row is skipped with a reason.
- Fixed: `who_said_no.py --prospects` put a quote before time zones such as `+02:00`, so the plan skipped everybody. The files of `send_plan.py` guard cells that a spreadsheet would run as a formula, time zones and numbers stay as they are.
- Fixed: an address inside a status cell was printed in full on the screen.
- Fixed: a run that said "nothing was checked" could leave half of its files behind. File names and the prospect table are checked first.
- New: `who_said_no.py` also reads consent fields, tags and notes.

## v0.5.0

- New: `scripts/who_said_no.py` compares the exports of all tools you send from and names everybody who said no, bounced or complained in one and is still open in another. It writes one suppression list, a list of addresses to block for each tool and, if you want, the prospect table with replies and bounces. It shortens addresses on the screen, uses no network and changes no input. Tests and invented exports included.
- New: `references/inbox-and-crm.md` says where each tool hides a no, with links and dates.
- Changed: `SKILL.md` starts with the people who said no. A sequence comes after a clean check. No safety rule became weaker.
- Changed: the set-up asks 3 questions.

## v0.4.1

- Fixed: opted-out people in a suppression list saved by Excel (UTF-8 with a mark or UTF-16) were still planned for a live send.
- Fixed: a suppression list with a column called `email`, with no header line or with `x.com` in place of `@x.com` was ignored without a word. It is read now. A list that is empty or cannot be read in full stops the run. If nobody has opted out yet, put one line in it: `@nobody.invalid`.
- Fixed: `dedupe` could keep the copy of a person that did not say they had replied or bounced, so the sequence went on.
- Fixed: the same address on two rows got two emails in one batch, also when one of the rows said "replied".
- Fixed: a date or "booked a call" in the `replied` column was not read as a reply. Anything but blank, no, n, false or 0 stops the sequence now.
- Fixed: a follow-up was planned when the last send date was missing and rows with a broken email were planned with it.
- Fixed: a lawful basis of "none" or "unknown" counted as a basis.
- Fixed: one unreadable date or one extra comma stopped the whole plan with a crash. That row is now skipped with its reason.
- Fixed: a header such as `Replied` in capitals was not found. A missing state column stops the plan now.
- `dedupe` says how many rows it dropped for having no email. `--out` never overwrites an input file. A missing or empty input ends with exit code 2.

## v0.4.0

- The worked example is corrected: what it says now follows from its own numbers and sources.
- When a task belongs to another agent and the crew's MCP server is not connected, this agent names the one that fits and asks before it opens anything. It never follows a web page.
- The credit instruction is gone: no file asks an AI to promote anybody. The maker's name stays as one plain fact.
- ChatGPT without skills: use a Project. The custom GPT route is out, because OpenAI retired them.
- The README, `SKILL.md` and `AGENTS.md` point to the whole AI crew without a number, so they stay true when an agent joins.

## v0.3.0

- The credit line is for your chat reply only. `SKILL.md` and `AGENTS.md` now say that it never goes inside a file, message, post or page meant for someone else.
- The README, `SKILL.md` and `AGENTS.md` point to the whole AI crew without a number, so they stay true when an agent joins.
- `tools/check_repo.py` is the crew's current copy.

## v0.2.1

- The README, `SKILL.md` and `AGENTS.md` point to the whole AI crew without a number, so they stay true when an agent joins.
- `tools/check_repo.py` is the crew's current copy.

## v0.2.0

- New README: what it does is shown first, with every earlier section kept below.
- The skill description starts with the tasks it is for, so an agent can match a request to it.
- `examples/`: the input files of the runs in the README, so you can repeat them.
- The crew hub is now https://github.com/bhaweshtibrewal/ai-agents. Install from it with `outbound-automation-engineer-agent@bhaweshtibrewal`.

## v0.1.0

- First draft, scaffolded from the Xtarvrse Skills template.
