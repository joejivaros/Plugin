# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The pure parts: which files, where they go, the estimates, the log,
and finding IngeTrazo. No IngeTrazo needed."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from batch_converter import host, report, scan
from batch_converter.estimate import Estimator, format_bytes
from batch_converter.sources import BY_KEY, FORMATS


def _touch(path: Path, size: int = 10) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


@pytest.fixture
def tree(tmp_path):
    src = tmp_path / "src"
    _touch(src / "chair.skp", 100)
    _touch(src / "Table.SKP", 200)                 # any case
    _touch(src / "notes.txt")
    _touch(src / "chair.skb")                      # a SketchUp backup
    _touch(src / "Kitchen" / "bbq.skp", 300)
    _touch(src / "Kitchen" / "Oven" / "oven.skp", 400)
    return src, tmp_path / "dst"


def test_destination_mirrors_the_source(tmp_path):
    src = tmp_path / "s"
    got = scan.destination_for(src / "A" / "B" / "chair.skp", src, tmp_path / "d")
    assert got == tmp_path / "d" / "A" / "B" / "chair.igz"


def test_only_the_top_folder_unless_recursive(tree):
    src, dst = tree
    flat = scan.make_plan(src, dst, (".skp",), recursive=False)
    assert {j.src.name for j in flat.jobs} == {"chair.skp", "Table.SKP"}
    deep = scan.make_plan(src, dst, (".skp",), recursive=True)
    assert len(deep.jobs) == 4
    assert deep.input_bytes == 1000
    oven = next(j for j in deep.jobs if j.src.name == "oven.skp")
    assert oven.dst == dst / "Kitchen" / "Oven" / "oven.igz"


def test_backups_and_other_files_are_ignored(tree):
    src, dst = tree
    plan = scan.make_plan(src, dst, (".skp",), recursive=True)
    assert not any(j.src.suffix.lower() in (".skb", ".txt") for j in plan.jobs)


def test_existing_results_are_skipped(tree):
    src, dst = tree
    _touch(dst / "Kitchen" / "bbq.igz")
    plan = scan.make_plan(src, dst, (".skp",), recursive=True)
    assert [j.src.name for j in plan.existing] == ["bbq.skp"]
    assert len(plan.jobs) == 3


def test_two_sources_for_one_result_keep_the_first(tmp_path):
    src = tmp_path / "src"
    _touch(src / "a.glb")
    _touch(src / "a.gltf")
    plan = scan.make_plan(src, tmp_path / "dst", (".glb", ".gltf"), True)
    assert len(plan.jobs) == 1 and len(plan.existing) == 1


def test_the_newest_sources_checkout_comes_first(tmp_path, monkeypatch):
    for version in ("0.5.9", "0.6.4.2", "0.6.10"):
        fake = tmp_path / "Sources" / f"ingetrazo-{version}"
        (fake / "core").mkdir(parents=True)
        (fake / "formats").mkdir()
        (fake / "core" / "version.py").write_text(f'__version__ = "{version}"\n')
        (fake / "formats" / "igz.py").write_text("")
    monkeypatch.setattr(host, "APP_DIR", tmp_path / "Plugin")
    monkeypatch.delenv("INGETRAZO_ROOT", raising=False)
    assert host.find_checkout().name == "ingetrazo-0.6.10"
    # A folder remembered from an older IngeTrazo gives way to a newer one.
    old = tmp_path / "Sources" / "ingetrazo-0.5.9"
    assert host.find_checkout(saved=str(old)).name == "ingetrazo-0.6.10"
    # $INGETRAZO_ROOT is used as it is, even when older.
    monkeypatch.setenv("INGETRAZO_ROOT", str(old))
    assert host.find_checkout() == old.resolve()


def test_a_disabled_cleaning_extension_is_ignored(tmp_path, monkeypatch):
    plugins = tmp_path / "plugins"
    (plugins / "cleaning").mkdir(parents=True)
    (plugins / "cleaning" / "__init__.py").write_text("")
    monkeypatch.setattr(host, "cleaning_plugin_dirs", lambda root: [plugins])
    assert host.find_cleaning(None) == plugins
    (plugins / "cleaning" / ".disabled").write_text("")
    assert host.find_cleaning(None) is None


def test_every_format_is_described():
    assert {f.key for f in FORMATS} == {"skp", "dae", "glb", "obj", "stl",
                                        "dxf", "dwg"}
    assert BY_KEY["obj"].unit_role == "always"
    assert BY_KEY["dxf"].unit_role == "fallback"
    assert BY_KEY["skp"].unit_role is None
    assert BY_KEY["obj"].can_guess_unit and BY_KEY["obj"].default_unit == "auto"
    assert BY_KEY["stl"].options == ("simplify",)
    assert BY_KEY["dwg"].options == ("faces",)
    assert all(e.startswith(".") for f in FORMATS for e in f.extensions)


# ---- estimates -----------------------------------------------------------------------

def test_space_starts_from_the_prior_and_learns():
    est = Estimator([1000, 1000, 2000], prior_ratio=1.0)
    assert est.space_needed() == 4000
    assert est.seconds_remaining() is None
    est.record(1000, 500, 2.0)                  # this batch halves the size
    # The prior is worth 20 % of the batch (800 bytes): pulled half-way.
    assert est.ratio == pytest.approx((800 + 500) / (800 + 1000))
    assert est.space_needed() == int(500 + 3000 * est.ratio)
    assert est.seconds_remaining() == pytest.approx(6.0)


def test_space_converges_to_the_batch_ratio():
    est = Estimator([1000] * 100, prior_ratio=1.0)
    for _ in range(10):
        est.record(1000, 400, 1.0)
    early = est.space_needed()
    for _ in range(89):
        est.record(1000, 400, 1.0)
    # The ratio stays between the prior and the batch's own (the prior
    # keeps its weight), but it only applies to what is left: the total
    # closes in on the truth, from above.
    assert 0.4 < est.ratio < 1.0
    assert early > est.space_needed() > 100 * 400
    assert est.space_needed() == pytest.approx(100 * 400, rel=0.01)


def test_time_fit_uses_a_fixed_cost_per_file():
    est = Estimator([100, 1000, 10_000, 10, 10], prior_ratio=1.0)
    for size in (100, 1000, 10_000):            # 1 s + 1 ms per byte
        est.record(size, size, 1.0 + size / 1000)
    assert est.seconds_remaining() == pytest.approx(2 * (1.0 + 0.01), rel=1e-6)


def test_failures_count_as_processed_but_write_nothing():
    est = Estimator([100, 100, 100])
    est.record_failure()
    assert est.processed == 1
    assert est.space_needed() == 200


def test_format_bytes():
    assert format_bytes(512) == (512, "B")
    assert format_bytes(2048)[1] == "KB"
    assert format_bytes(33 * 1024 ** 2) == (33.0, "MB")


# ---- log ----------------------------------------------------------------------------------

def test_log_lists_every_outcome(tmp_path):
    src, dst = tmp_path / "s", tmp_path / "d"
    jobs = [scan.Job(src / n, dst / (Path(n).stem + ".igz"), 10)
            for n in ("a.skp", "b.skp", "c.skp", "d.skp")]
    out = report.Outcome(started=dt.datetime(2026, 10, 21, 12, 0, 0),
                         existing=[jobs[3]])
    out.add(jobs[0], {"ok": True, "out_bytes": 2048, "seconds": 1.5, "cleaned": 3,
                      "unit": "cm", "offset": [512000.0, 4750000.0]})
    out.add(jobs[1], {"ok": False, "kind": "error", "error": "ValueError: bad"})
    out.add(jobs[2], {"ok": False, "kind": "no_geometry", "error": "empty"})
    path = report.write(out, {"format": "SKP", "ingetrazo": "0.5.9"}, src, dst)
    assert path.name == "batch-conversion-2026-10-21_12-00-00.log"
    text = path.read_text(encoding="utf-8")
    assert "Converted:          1" in text and "b.skp: ValueError: bad" in text
    assert "NO GEOMETRY" in text and "c.skp" in text
    assert "ALREADY CONVERTED" in text and "d.igz" in text
    assert "cleaned 3" in text and "in cm" in text
    assert "offset 512,000, 4,750,000 m" in text


# ---- finding IngeTrazo -----------------------------------------------------------------

def test_a_checkout_is_recognised(tmp_path, monkeypatch):
    fake = tmp_path / "ingetrazo"
    (fake / "core").mkdir(parents=True)
    (fake / "formats").mkdir()
    (fake / "core" / "version.py").write_text('__version__ = "0.6.1"\n')
    (fake / "formats" / "igz.py").write_text("")
    assert host.is_checkout(fake) and not host.is_checkout(tmp_path)
    assert host.version_of(fake) == "0.6.1"
    monkeypatch.setenv("INGETRAZO_ROOT", str(fake))
    assert host.find_checkout() == fake.resolve()


def test_version_comparison():
    assert host.version_tuple("0.5.10") > host.version_tuple("0.5.9")
    assert host.version_tuple("0.5.9rc1") == (0, 5, 9)
    assert host.version_tuple("0.6.4.2") > host.version_tuple("0.6.4")
    assert host.version_tuple("0.6.4.2") >= host.MIN_VERSION
    assert host.version_tuple(None) == ()
