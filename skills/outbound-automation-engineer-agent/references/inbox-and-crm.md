# Inbox scan and CRM sync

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
