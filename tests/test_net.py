# -*- coding: utf-8 -*-
"""HttpClient.map 的“整体时限”测试（全部离线，不碰网络）。

背景：config 里 `fetch.deadline_seconds` 写着是「整轮抓取的硬闸门」，
实测旧实现根本不是硬闸门 —— 见下面 test_deadline_is_a_hard_gate 的注释。
"""
from __future__ import annotations

import time

from src.net import FetchResult, HttpClient


class _SlowClient(HttpClient):
    """把真实网络请求换成一个可控的慢操作。"""

    def __init__(self, sleep_seconds: float = 1.0):
        super().__init__({"max_workers": 4})
        self.sleep_seconds = sleep_seconds

    def get(self, url, accept=None, timeout=None):
        time.sleep(self.sleep_seconds)
        return FetchResult(url, True, 200, b"x")


def test_deadline_is_a_hard_gate():
    client = _SlowClient(sleep_seconds=1.0)
    t0 = time.monotonic()
    out = client.map([("slow", "https://example.test/x", None)],
                     deadline_seconds=0.3)
    elapsed = time.monotonic() - t0

    # 回归：旧实现用 `with ThreadPoolExecutor(...)`，退出 with 时
    # shutdown(wait=True) 会把还在跑的请求全部等到结束，
    # 于是 deadline 到了之后还要再等将近 1 秒（生产上是 20s 超时 × 重试）。
    assert elapsed < 0.8, f"deadline 没起作用，实际耗时 {elapsed:.2f}s"
    assert out["slow"].ok is False
    assert "超过整体时限" in out["slow"].error


def test_all_jobs_are_returned_when_nothing_times_out():
    class _Fast(_SlowClient):
        def get(self, url, accept=None, timeout=None):
            return FetchResult(url, True, 200, b"x")

    client = _Fast()
    seen = []
    out = client.map(
        [("a", "u1", None), ("b", "u2", None)],
        on_done=lambda key, res: seen.append(key),
        deadline_seconds=5,
    )

    assert set(out) == {"a", "b"}
    assert all(r.ok for r in out.values())
    assert sorted(seen) == ["a", "b"]
