# Changelog

All notable changes to Outbound Automation Engineer Agent are listed here. Versions follow semantic versioning.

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
