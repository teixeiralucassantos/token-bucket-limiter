import pytest

from token_bucket_limiter import TokenBucket


def make_clock(start=0.0):
    clock = [start]

    def time_fn():
        return clock[0]

    return clock, time_fn


class TestConstruction:
    def test_non_positive_capacity_raises(self):
        with pytest.raises(ValueError):
            TokenBucket(capacity=0, refill_rate=1)

    def test_non_positive_refill_rate_raises(self):
        with pytest.raises(ValueError):
            TokenBucket(capacity=5, refill_rate=0)

    def test_starts_full(self):
        clock, time_fn = make_clock()
        b = TokenBucket(capacity=5, refill_rate=1, time_fn=time_fn)
        assert b.available_tokens() == 5


class TestConsumption:
    def test_consuming_within_capacity_succeeds(self):
        clock, time_fn = make_clock()
        b = TokenBucket(capacity=5, refill_rate=1, time_fn=time_fn)
        assert b.try_consume() is True

    def test_a_burst_up_to_capacity_is_allowed_then_blocked(self):
        clock, time_fn = make_clock()
        b = TokenBucket(capacity=5, refill_rate=1, time_fn=time_fn)
        results = [b.try_consume() for _ in range(6)]
        assert results == [True, True, True, True, True, False]

    def test_consuming_more_than_available_fails_without_partial_spend(self):
        clock, time_fn = make_clock()
        b = TokenBucket(capacity=5, refill_rate=1, time_fn=time_fn)
        assert b.try_consume(amount=10) is False
        assert b.available_tokens() == 5  # nothing was spent on the failed attempt

    def test_non_positive_amount_raises(self):
        clock, time_fn = make_clock()
        b = TokenBucket(capacity=5, refill_rate=1, time_fn=time_fn)
        with pytest.raises(ValueError):
            b.try_consume(amount=0)


class TestRefill:
    def test_tokens_refill_proportionally_to_elapsed_time(self):
        clock, time_fn = make_clock()
        b = TokenBucket(capacity=5, refill_rate=1, time_fn=time_fn)
        b.try_consume(amount=5)
        clock[0] = 2.0
        assert b.available_tokens() == 2.0

    def test_refill_is_capped_at_capacity(self):
        clock, time_fn = make_clock()
        b = TokenBucket(capacity=5, refill_rate=1, time_fn=time_fn)
        b.try_consume(amount=5)
        clock[0] = 1000.0
        assert b.available_tokens() == 5

    def test_fractional_refill_accumulates_without_truncation_loss(self):
        """The core correctness concern: tokens are stored as a
        float, so 1000 tiny 1ms refill steps at a rate of 10/sec
        should sum to approximately 10.0 tokens, not be rounded down
        to zero on every individual step."""
        clock, time_fn = make_clock()
        b = TokenBucket(capacity=100, refill_rate=10, time_fn=time_fn)
        b.try_consume(amount=100)
        for _ in range(1000):
            clock[0] += 0.001
            b._refill()
        assert abs(b.available_tokens() - 10.0) < 0.01

    def test_no_time_elapsed_means_no_refill(self):
        clock, time_fn = make_clock()
        b = TokenBucket(capacity=5, refill_rate=1, time_fn=time_fn)
        b.try_consume(amount=5)
        assert b.available_tokens() == 0


class TestTimeUntilAvailable:
    def test_zero_when_enough_tokens_are_already_available(self):
        clock, time_fn = make_clock()
        b = TokenBucket(capacity=5, refill_rate=1, time_fn=time_fn)
        assert b.time_until_available(amount=3) == 0.0

    def test_positive_wait_when_tokens_are_insufficient(self):
        clock, time_fn = make_clock()
        b = TokenBucket(capacity=5, refill_rate=1, time_fn=time_fn)
        b.try_consume(amount=5)
        assert b.time_until_available(amount=3) == 3.0

    def test_wait_time_accounts_for_a_higher_refill_rate(self):
        clock, time_fn = make_clock()
        b = TokenBucket(capacity=5, refill_rate=2, time_fn=time_fn)
        b.try_consume(amount=5)
        assert b.time_until_available(amount=4) == 2.0

    def test_checking_wait_time_does_not_consume_any_tokens(self):
        clock, time_fn = make_clock()
        b = TokenBucket(capacity=5, refill_rate=1, time_fn=time_fn)
        b.time_until_available(amount=3)
        assert b.available_tokens() == 5
