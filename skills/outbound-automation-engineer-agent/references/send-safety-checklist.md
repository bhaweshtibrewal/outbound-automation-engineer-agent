# Send safety checklist

Run through every line before the first live plan. Any "no" means test mode stays on.

## Consent and law

- [ ] Every prospect row has a recorded lawful basis for cold contact.
- [ ] The list was not bought and was not built by scraping personal data.
- [ ] Someone checked the current anti-spam law and platform policy for each country and channel on the list.
- [ ] The compliance owner agreed the unsubscribe wording and how fast opt-outs are honoured.

## Identity

- [ ] Every sender has a real name and a named mailbox on the company domain.
- [ ] A real postal address is set in the config.
- [ ] Subjects are honest about what the message is.

## Rails

- [ ] `mode` is `test` until the owner says live.
- [ ] The test inbox is the owner's own address.
- [ ] Daily caps per sender and per recipient domain are set by the user.
- [ ] The send window and working days are set, checked in each prospect's local time.
- [ ] Batch size is set.
- [ ] The kill switch works: set it, run the plan, see it refuse.
- [ ] The suppression list is loaded, and every campaign reads the same list.

## Copy

- [ ] Every template has `{unsubscribe}`, `{postal_address}` and `{sender_name}`.
- [ ] `lint` is clean.
- [ ] Five assembled messages from a test plan were read in full.
- [ ] The owner approved every template.

## Config format

```json
{
  "mode": "test",
  "kill_switch": false,
  "test_inbox": "your own test inbox",
  "company": "Your company name",
  "postal_address": "Your real postal address",
  "unsubscribe": "Not for you? Reply stop and you will not get more of these emails.",
  "senders": [{"id": "s1", "name": "Sender name", "address": "the sender's mailbox on your domain", "daily_cap": 0}],
  "per_domain_daily_cap": 0,
  "batch_size": 0,
  "window": {"start": "HH:MM", "end": "HH:MM", "days": ["mon", "tue", "wed", "thu", "fri"]},
  "sequence": [{"step": 1, "gap_days": 0}, {"step": 2, "gap_days": 0}]
}
```

Every `0` and `HH:MM` above is yours to set. Lint fails while a cap is zero.
