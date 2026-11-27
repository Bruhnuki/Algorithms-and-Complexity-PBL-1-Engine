"""Our timing-jitter entropy is mixed with os.urandom, never instead of it."""
import os

from fixit.api import entropy


def test_ENT1_tokens_have_the_right_size_and_never_repeat():
    entropy.start()
    assert len(entropy.token_bytes(20)) == 20 and len(entropy.token_bytes(100)) == 100
    seen = {entropy.token_urlsafe(32) for _ in range(500)}
    assert len(seen) == 500 and all(len(t) >= 43 for t in seen)
    assert len(entropy.token_hex(4)) == 8


def test_ENT2_the_os_source_is_always_part_of_the_result(monkeypatch):
    base = dict(pool_digest=b"p" * 64, counter=1, t_ns=5, n=32)
    assert entropy.mix(b"a" * 32, **base) != entropy.mix(b"b" * 32, **base)           # change only os.urandom: the output changes
    assert entropy.mix(b"a" * 32, **base) == entropy.mix(b"a" * 32, **base)           # and it is a pure function of its inputs
    monkeypatch.setattr(os, "urandom", lambda n: b"\0" * n)                            # even with a dead OS source the jitter pool keeps tokens unique
    assert entropy.token_bytes(32) != entropy.token_bytes(32)


def test_ENT3_the_pool_keeps_gathering_jitter():
    entropy.start(interval=0.01)
    before = entropy.status()["samples"]
    import time
    time.sleep(0.3)
    assert entropy.status()["samples"] > before and entropy.status()["mixed_with_os_random"]


def test_ENT4_jitter_samples_vary():
    assert len({entropy._jitter_sample() for _ in range(20)}) > 15
