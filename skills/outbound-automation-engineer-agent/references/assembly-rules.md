# Assembly rules

Every email is built from blocks the owner approved. Nothing is written freehand at send time.

## Blocks

1. **Opening.** One line chosen by the prospect's profile (for example a different opening for a new company and an
   established one). Approved in advance.
2. **Insight.** Why you are writing: one observation about their situation, from their own public words.
3. **Proof.** One short line that makes the claim believable. Only facts the owner can show.
4. **One call to action.** One question or one next step.
5. **Sender block.** Sender name, company, postal address.
6. **Unsubscribe line.** In every message.

Copy for the blocks comes from the Sales Development Representative Agent. This skill only assembles and checks.

## Templates file

```json
{
  "1": {"subject": "A question about {company_name}",
        "lines": ["Hi {first_name},", "{opening}", "I read {public_quote}.", "{proof}",
                  "Would a short call next week help?", "{sender_name}", "{company}",
                  "{postal_address}", "{unsubscribe}"]},
  "2": {"subject": "Re: A question about {company_name}",
        "lines": ["!Hi {first_name},", "{second_angle}", "{sender_name}", "{postal_address}", "{unsubscribe}"]}
}
```

## Merge field rules

- Merge only the fields your list actually holds. A template that asks for a field nobody holds is a bug.
- A line whose field is blank is dropped. The rest of the message still goes.
- A line that starts with `!` is required. If its field is blank, the prospect is skipped and listed.
- A blank field in the subject skips the prospect.
- Anything left that looks like a placeholder (`{x}`, `[NAME]`, `TODO`) skips the prospect.
- A personal line may quote only the prospect's own public words. A person checks a sample. Never invent a detail to
  sound personal.

## Subject variants

You may rotate a few approved subjects per step. Keep each one honest about the message. Track replies per subject.
