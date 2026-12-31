# Every no, from every place

## Where the no gets lost

A no belongs to the person, not to the tool. Each tool keeps its own list and none tells the others.

| Place | What it does | So |
|---|---|---|
| Gmail mail merge | "You can't get a list of all unsubscribed recipients." Google also says that they still get mail when you send without mail merge or from another account of your domain (https://support.google.com/mail/answer/12921167) | Keep each notice mail in one folder and write the address into your own list the same day |
| Mailchimp | The export is a ZIP with separate files for subscribed, unsubscribed, non-subscribed and cleaned contacts (https://mailchimp.com/help/view-export-contacts/) | Give `who_said_no.py` all of them, not only the subscribed one |
| Sales tools (Instantly, lemlist, Smartlead and others) | Export with a status column. The words differ and change: not all could be confirmed at the source | Unknown words come back as LOOK. Look at one such person in the tool, then say `--no` or `--open` |
| CRM | A field that somebody has to tick | Export it with the field, also when it is empty |
| Phone, chat, a talk at an event | No tool sees it | Write it into the list yourself |

Pages read 31 Dec 2026.

**How fast?** In the USA an opt-out must be honoured within 10 business days, business mail to businesses is not exempt and each mail against
the rules can cost up to 53,088 USD (https://www.ftc.gov/business-guidance/resources/can-spam-act-compliance-guide-business, read 31 Dec
2026). Other countries have other rules and many ask for consent first. General information, not legal advice. Simplest rule for one
person: the same day, everywhere.

**When?** Before each run and once a week. Exports hold personal data: keep the folder out of git and delete it after the run.

The sending tool, not this script, reads the inbox. This page says what it must write back.

## Inbox scan (on a schedule you set)

| Found | Write to the row | Suppression | Next |
|---|---|---|---|
| Any reply | `replied = y` | No | Sequence stops. A person reads it |
| Positive reply | `replied = y`, class positive | No | To a person fast, with the whole thread |
| Stop word, unsubscribe, "remove me" | `replied = y` | Yes, at once | Confirm once if your policy says so, then silence |
| Complaint | `replied = y` | Yes, at once | Review the campaign |
| Hard bounce | `bounced = y` | Yes | Mark the contact in the CRM |
| Soft bounce | Note only | No | Retry rule set by you. Repeated soft bounces count as hard |
| Out of office | Nothing | No | Sequence carries on |

Stop words are a list the user keeps (stop, unsubscribe, remove, not interested and their local-language forms).
When unsure whether a reply is a stop, treat it as one.

## Suppression list

- One list for every campaign and every sender.
- Holds full addresses and whole domains (`@domain`) when a company asks for all its staff to be left alone.
- Nothing removes an entry except a fresh, recorded opt-in from that person.
- The plan step reads it in every mode, live included.

## CRM sync

- Log every send, reply and bounce against the CRM account, with the step and the sender.
- A bounced contact is marked so nobody else emails it.
- A positive reply creates or updates the opportunity and names the owner.
- Raw CRM pulls stay in an ignored folder, never in git.

Field mapping and the wiring go to the Revenue Operations Analyst Agent and the Integrations Engineer Agent.
