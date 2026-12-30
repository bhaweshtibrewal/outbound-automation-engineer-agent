# Worked example (invented)

Everything here is made up: the company, the senders, the prospects and every number.

## The ask

A small company sells scheduling software to clinics. Its sales lead writes: "We have 640 prospects from our event
sign-up sheet and past webinar registrants, all with consent recorded. Two reps will send. Set up the engine, but do
not send anything yet."

## Step 1. Config and lint

The lead sets: two senders with a daily cap of 34 each, a per-domain cap of 4, batch size 50, window 10:30 to 16:20
Monday to Friday in each prospect's local time, and a three-step sequence with gaps of 0, 6 and 11 days.

```text
$ python3 scripts/send_plan.py lint --config config.json --templates templates.json
config: postal_address is empty
template step 3: missing {unsubscribe}
```

The lead adds the postal address. The step 3 template gets its unsubscribe line. Lint is clean.

## Step 2. Dedupe and suppression

```text
$ python3 scripts/send_plan.py dedupe --prospects data/prospects.csv --out data/prospects.deduped.csv
kept 611, merged 29
$ python3 scripts/send_plan.py check-suppression --prospects data/prospects.deduped.csv --suppression data/suppression.csv --out data/hits.csv
removed 18
```

Of the 18, 14 were on the suppression list from an older campaign and 4 had no lawful basis recorded.

## Step 3. Test plan

```text
$ python3 scripts/send_plan.py plan --config config.json --templates templates.json \
    --prospects data/prospects.deduped.csv --suppression data/suppression.csv \
    --now 2027-04-14T11:00 --out out/
planned 50 (test mode), skipped 561. Nothing was sent.
```

Every planned row is addressed to the lead's own test inbox. The real address sits in `intended_to`. Skips include
"batch full", "outside the local send window" for prospects whose local time was evening and 6 rows with
"required line has a blank field" because the first name was missing.

## Step 4. Sample read

The lead reads five messages in full. One opening line reads oddly for clinics with one doctor. Copy goes back to the
Sales Development Representative Agent for a second opening variant.

## Step 5. Go live

After the copy is fixed and approved, the lead sets `"mode": "live"` and runs `plan --live`. The 14 suppressed
addresses and the 4 without a lawful basis are still skipped. The plan goes to the sending tool.

## Step 6. First week

| Sender | Sent | Replies | Positive | Bounces | Unsubscribes |
|---|---|---|---|---|---|
| s1 | 148 | 9 | 3 | 2 | 1 |
| s2 | 151 | 6 | 2 | 5 | 0 |

s2's bounce rate is higher. The lead checks s2's list segment with the Revenue Operations Analyst Agent before the
next run. The five positive replies go to the reps the same day with their threads.
