import json

import numpy as np
import pytest

import local_models as lm
import payoffs
import trace_data
from common import block_test, csv_rows


def test_duration_cutoffs(monkeypatch, tmp_path):
    assert [lm.sample_size(1000, r) for r in [549, 550, 1099, 1100]] == [32, 48, 48, 64]
    with pytest.raises(ValueError):
        lm.sample_size(0, 0)
    file = tmp_path / "size.json"
    monkeypatch.setattr(lm, "COVERAGE", file)
    assert len(lm.segments("direct4k")) == 1
    file.write_text(json.dumps(dict(elapsed_seconds=100, usable_seconds=56, blocks=64)))
    with pytest.raises(ValueError):
        lm.locked_blocks()


@pytest.mark.parametrize("n", [32, 48, 64])
def test_disjoint_loader_segments_and_trace_concatenation(monkeypatch, tmp_path, n):
    file = tmp_path / "size.json"
    monkeypatch.setattr(lm, "COVERAGE", file)
    file.write_text(
        json.dumps(
            dict(
                elapsed_seconds=100,
                usable_seconds={32: 40, 48: 60, 64: 110}[n],
                blocks=n,
            )
        )
    )
    key = "direct4k"
    assert lm.locked_blocks() == n
    monkeypatch.setitem(lm.PLANS, key, (lm.Q4, lm.KEEP, 6001, n, 4))
    parts = lm.segments(key)
    assert parts[0][1][2:4] == (6001, 32)
    assert len(parts) == 1 + (n > 32)
    assert lm.segments("direct41") == [("direct41", lm.PLANS["direct41"])]
    if n > 32:
        assert parts[1][1][2:4] == (6033, n - 32)

    def dummy(tag, spec, *, recheck):
        _, _, start, count, _ = spec
        return [
            dict(seed=s, role=r, forfeit=0, audit=1, score=1)
            for s in range(start, start + count)
            for r in range(4)
        ], []

    monkeypatch.setattr(trace_data, "batch", dummy)
    monkeypatch.setattr(trace_data, "DATA", tmp_path)
    trace_data.convert(key)
    actual = csv_rows(tmp_path / (key + ".csv"))
    assert len(actual) == 4 * n and int(actual[-1]["seed"]) == 6000 + n
    trace_data.convert(key, recheck=True)
    path = tmp_path / (key + ".csv")
    path.write_bytes(path.read_bytes() + b"invalid")
    with pytest.raises(AssertionError):
        trace_data.convert(key, recheck=True)
    assert path.read_bytes().endswith(b"invalid")


def test_unequal_edge_intervals_use_every_block_and_complement(monkeypatch, tmp_path):
    monkeypatch.setattr(payoffs, "OUT", tmp_path)
    edges = [np.zeros((40, 4)), np.ones((24, 4)), np.zeros((24, 4))]
    for y in edges:
        y[:3] = 1 - y[:3]
    g = payoffs.graph(
        "demo", edges, [("x", "y"), ("x", "z"), ("y", "z")], ["x", "y", "z"]
    )
    q = g["matrix"]
    assert q[0, 1] == 3 / 40 and q[0, 2] == 21 / 24
    assert len(g["resolved"]) == 1
    assert g["resolved"] == g["point"]
    np.testing.assert_allclose(q + q.T, 1)
    for row, y in zip(csv_rows(tmp_path / "demo_payoffs.csv"), edges, strict=True):
        _, lo, hi, _ = block_test(y.mean(-1), 0.5, 0.05 / 3)
        np.testing.assert_allclose(
            [float(row["sim_lo"]), float(row["sim_hi"])], [lo, hi]
        )
