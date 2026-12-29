# Engine design

## The store

A single table holds everything. Each prospect has one row with its full state. No second copy of the state lives anywhere
else, so nothing drifts.

| Column | Meaning |
|---|---|
| `prospect_id` | Your own id |
| `email` | Lower case, trimmed, one row per address |
| `lawful_basis` | Why you may contact this person, as recorded by whoever owns compliance. Blank = skipped |
| `owner` | Sender id. One prospect, one sender, for the whole sequence |
| `tz_offset` | The prospect's offset from UTC, like `+02:00`. Blank = skipped |
| `step` | The last step sent. `0` = not started |
| `last_sent` | Date of the last send |
| `replied` | Set by the inbox scan. Any reply stops the sequence |
| `bounced` | Set by the inbox scan on a hard bounce |
| `crm_id` | The account or contact id in the CRM |
| merge fields | Only fields you really hold, like first name or a public quote |

## Sequence state

```text
step 0 --plan--> step 1 --gap--> step 2 --gap--> ... --> last step --> finished
   any reply ------------------------------------------------> stopped
   hard bounce, stop word, unsubscribe -----------------------> stopped + suppression list
```

- A fixed number of steps, each a new angle in the same thread. The number and the gap before each step are
  parameters in the config.
- Any reply stops the sequence for that prospect, positive or not. A person takes it from there.

## Running safely

- **Lock.** A run writes a lock file and removes it when it ends. A second run that finds the lock stops at once. Two
  overlapping runs would double-send.
- **Kill switch.** One config value, `kill_switch: true`, stops all planning. Use it the moment bounces or complaints
  rise.
- **Batch size.** Each run plans at most `batch_size` messages, so a mistake stays small.
- **Own mailbox per sender.** Every sender uses a named mailbox on the company domain, with domain
  authentication set up. Check your mailbox provider's current bulk sender policy.
- **Sending is elsewhere.** `send_plan.py` writes `plan.csv`. A person or a separate sending tool acts on it, and only
  after the owner's yes. Keep the sending step simple and switchable.

## Measurement

Weekly per sender: sent, replies, positive replies, bounces and unsubscribes. Opens are a weak signal: privacy
features and security scanners open mail on their own. Judge on replies.
