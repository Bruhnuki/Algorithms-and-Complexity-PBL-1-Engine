"""Our own hardware-timing entropy, mixed WITH the operating system's secure random source (never instead of it).

A background thread measures timing jitter on this machine: how long tiny fixed jobs take on the CPU clock, how late the scheduler wakes a sleeping
thread, and how the clocks drift against each other. Those nanosecond differences depend on heat, load, cache state, interrupts and the memory bus,
so they are hard for an outsider to predict. They are folded into a SHA3-512 pool.

Every token is SHA3-512(os.urandom + pool + counter + time), expanded as needed. Because os.urandom is always inside the hash, the result is at least
as strong as the OS source alone: the jitter can only add unpredictability, never remove it. It is a supplement, not a proof of extra entropy.
We read no mouse, keyboard, microphone or sensor data: nothing about the user is collected."""
from __future__ import annotations

import base64
import hashlib
import os
import threading
import time

_lock = threading.Lock()
_pool = hashlib.sha3_512(b"fixit-entropy-pool-v1" + os.urandom(32))
_counter = 0
_samples = 0
_started = False


def _jitter_sample() -> bytes:
    """A few nanosecond timings that vary from run to run."""
    t0 = time.perf_counter_ns()
    x = 0
    for i in range(200):          # a fixed small job: its duration wobbles with cache, frequency and interrupts
        x = (x * 31 + i) & 0xFFFFFFFF
    t1 = time.perf_counter_ns()
    time.sleep(0)                 # hand the CPU to the scheduler and measure how long it takes to come back
    t2 = time.perf_counter_ns()
    time.sleep(0.0005)            # how late the OS wakes us up
    t3 = time.perf_counter_ns()
    return b"|".join(str(v).encode() for v in (t1 - t0, t2 - t1, t3 - t2, t3, time.monotonic_ns() - t3, time.process_time_ns(), x))


def add(data: bytes) -> None:
    global _samples
    with _lock:
        _pool.update(data)
        _samples += 1


def _loop(interval: float) -> None:
    while True:
        add(_jitter_sample())
        time.sleep(interval)


def start(interval: float = 0.05) -> None:
    """Begin gathering in the background (once). Safe to call many times."""
    global _started
    if _started:
        return
    _started = True
    for _ in range(64):           # a first burst, so the pool already holds jitter before the first request
        add(_jitter_sample())
    threading.Thread(target=_loop, args=(interval,), daemon=True, name="entropy").start()


def mix(os_bytes: bytes, pool_digest: bytes, counter: int, t_ns: int, n: int) -> bytes:
    """Pure: expand os_bytes + pool + counter + time into n bytes (SHA3-512 in counter mode)."""
    out, block = b"", 0
    while len(out) < n:
        out += hashlib.sha3_512(os_bytes + pool_digest + counter.to_bytes(8, "big") + t_ns.to_bytes(8, "big") + block.to_bytes(4, "big")).digest()
        block += 1
    return out[:n]


def token_bytes(n: int = 32) -> bytes:
    global _counter
    with _lock:
        _counter += 1
        digest, count = _pool.copy().digest(), _counter
        _pool.update(count.to_bytes(8, "big") + time.perf_counter_ns().to_bytes(8, "big"))   # each request also stirs the pool
    return mix(os.urandom(max(32, n)), digest, count, time.time_ns(), n)


def token_urlsafe(n: int = 32) -> str:
    return base64.urlsafe_b64encode(token_bytes(n)).rstrip(b"=").decode()


def token_hex(n: int = 32) -> str:
    return token_bytes(n).hex()


def status() -> dict:
    return {"started": _started, "samples": _samples, "requests": _counter, "mixed_with_os_random": True}


def explain(n: int = 16) -> dict:
    """One real token with every ingredient shown, for the security page: the OS bytes, the pool state, and the mixed result."""
    global _counter
    with _lock:
        _counter += 1
        digest, count = _pool.copy().digest(), _counter
        _pool.update(count.to_bytes(8, "big") + time.perf_counter_ns().to_bytes(8, "big"))
    osb, t_ns = os.urandom(max(32, n)), time.time_ns()
    out = mix(osb, digest, count, t_ns, n)
    return {"os_random": osb[:n].hex(), "pool_digest": digest[:n].hex(), "counter": count, "time_ns": t_ns, "result": out.hex(), "samples_in_pool": _samples,
            "jitter_now": _jitter_sample().decode()}
