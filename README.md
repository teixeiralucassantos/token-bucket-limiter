# token-bucket-limiter

A token-bucket rate limiter with gradual refill: a bucket holds up to
`capacity` tokens, refills continuously at `refill_rate` tokens per
second, and a request is allowed only if enough tokens are available
right now - letting through short bursts up to the bucket's capacity
while enforcing a steady average rate over time.

## Decisions worth knowing

- **Tokens are stored as a float, not an int**, specifically so many
  small refill steps (e.g. one check per millisecond) don't lose
  fractional tokens to truncation - a token only becomes "whole"
  when a caller actually spends one. 1000 refill steps of 1ms each at
  a rate of 10 tokens/sec correctly sum to ~10.0 tokens, not zero.
- **Refill is computed lazily, from elapsed wall-clock time, on every
  call** (`try_consume`, `available_tokens`, `time_until_available`)
  rather than with a background timer/thread - simpler, and exactly
  equivalent in effect since the bucket only needs to know how many
  tokens have accumulated since it was last checked.
- **A failed `try_consume` spends nothing.** Requesting more tokens
  than are currently available returns `False` and leaves the
  bucket's token count untouched - there's no partial spend on a
  rejected request.
- **`time_until_available` is a pure read** - it refills the internal
  count (so it reflects the current state accurately) but never
  subtracts tokens, so a caller can check "how long until I can
  afford this?" without it counting as an attempt.

## Usage

```python
from token_bucket_limiter import TokenBucket

limiter = TokenBucket(capacity=20, refill_rate=10)  # burst of 20, 10/sec sustained

if limiter.try_consume():
    handle_request()
else:
    wait = limiter.time_until_available()
    reject_with_retry_after(wait)
```

## Tests

`pytest` (15 tests) plus an end-to-end demo: a realistic API-rate-
limiting scenario (burst capacity 20, sustained rate 10/sec) driven
by a manually advanced fake clock - an initial burst of 25 requests
letting exactly 20 through, a 1-second refill allowing exactly 10
more, and a very long wait confirming the bucket caps at capacity
rather than accumulating unboundedly.

- `test_fractional_refill_accumulates_without_truncation_loss` is
  the direct regression coverage for the float-token decision.
- `test_a_burst_up_to_capacity_is_allowed_then_blocked` and
  `test_refill_is_capped_at_capacity` cover the two defining
  behaviors of a token bucket (bursty but rate-limited).
- `test_consuming_more_than_available_fails_without_partial_spend`
  and `test_checking_wait_time_does_not_consume_any_tokens` cover the
  no-side-effect-on-failure/read-only-check decisions.

## Known limitations

- Single-process, in-memory only - no distributed rate limiting
  across multiple processes or machines sharing one logical limit.
- Not thread-safe: concurrent calls to `try_consume` from multiple
  threads on the same bucket could race on the read-modify-write of
  the token count, with no lock guarding it.
- `time_fn` defaults to `time.monotonic`, which is appropriate for
  measuring elapsed intervals but is not wall-clock time - this is
  intentional (monotonic time can't go backward from an NTP
  adjustment) but worth knowing if the clock's absolute value is
  ever inspected directly.
