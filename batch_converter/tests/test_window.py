# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The window, headless, with both runners: the stand-alone app's worker
process and the extension's in-process engine. A run over a folder tree,
skipping what exists, Cancel after the current file, a crashed worker."""
from __future__ import annotations

import time

import pytest

from batch_converter import ui
from conftest import ROOT, needs_ingetrazo, write_source

pytestmark = needs_ingetrazo


def _wait(qapp, cond, secs=120):
    end = time.time() + secs
    while not cond() and time.time() < end:
        qapp.processEvents()
        time.sleep(0.01)
    assert cond(), "timed out"


@pytest.fixture
def tree(tmp_path, qapp):
    src = tmp_path / "src"
    for rel in ("a.obj", "Kitchen/b.obj", "Kitchen/Oven/c.obj", "Bath/d.obj"):
        write_source("obj", src / rel)
    (src / "Kitchen" / "notes.txt").write_text("not a model")
    return src, tmp_path / "dst"


@pytest.fixture(params=["worker", "in_process"])
def window(request, qapp, settings, monkeypatch):
    from PySide6.QtGui import QDesktopServices

    from batch_converter import ui
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl",
                        staticmethod(lambda url: opened.append(url) or True))
    if request.param == "worker":
        win = ui.ConverterWindow(ROOT, settings)
    else:
        from batch_converter.engine import InProcessRunner
        win = ui.ConverterWindow(settings=settings, embedded=True,
                                 runner_factory=lambda w: InProcessRunner(None, w))
    win.mode = request.param
    win.opened = opened
    win.show()
    _wait(qapp, lambda: win.runner.hello is not None)
    yield win
    if win.runner.busy:
        win.runner.cancel()
        _wait(qapp, lambda: not win.runner.busy)
    win._summary_box = None
    win.close()


def _setup(win, src, dst, recursive=True):
    win.format.setCurrentIndex(win.format.findData("obj"))
    win.source.setText(str(src))
    win.dest.setText(str(dst))
    win.recursive.setChecked(recursive)
    win.refresh_plan()


def test_formats_follow_the_worker(window):
    hello = window.runner.hello
    model = window.format.model()
    for i in range(window.format.count()):
        reason = hello["formats"][window.format.itemData(i)]
        assert model.item(i).isEnabled() == (reason is None)


def test_unit_selector_only_for_formats_that_need_it(window):
    window.format.setCurrentIndex(window.format.findData("skp"))
    assert window.unit.isHidden()
    assert window.simplify.isHidden() and window.faces.isHidden()
    window.format.setCurrentIndex(window.format.findData("stl"))
    assert not window.unit.isHidden() and window.unit_key() == "mm"
    assert not window.simplify.isHidden()
    assert window.unit.findData("auto") < 0            # STL: no guessing
    window.format.setCurrentIndex(window.format.findData("obj"))
    assert window.unit_key() == "auto"                 # IngeTrazo's preselection
    window.format.setCurrentIndex(window.format.findData("dwg"))
    assert not window.faces.isHidden() and window.simplify.isHidden()


def test_options_follow_the_format(window):
    window.format.setCurrentIndex(window.format.findData("stl"))
    window.simplify.setCurrentIndex(window.simplify.findData("none"))
    window.faces.setChecked(True)                      # not an STL question
    opts = window.options()
    assert opts["simplify"] == "none" and opts["faces"] is False
    window.format.setCurrentIndex(window.format.findData("dxf"))
    opts = window.options()
    assert opts["faces"] is True and opts["simplify"] == "principal"
    assert opts["unit"] == "mm" and opts["thumbnail"] is True


def test_plan_shows_count_and_space_before_run(window, tree):
    src, dst = tree
    _setup(window, src, dst, recursive=False)
    assert window.counter.text() == "0/1"
    _setup(window, src, dst, recursive=True)
    assert window.counter.text() == "0/4"
    assert "Space needed at destination" in window.space_label.text()
    assert window.run_btn.isEnabled()


def test_run_mirrors_the_tree_and_opens_the_destination(window, tree, qapp):
    src, dst = tree
    _setup(window, src, dst)
    window.open_dest.setChecked(True)
    assert window.run()
    assert not window.source.isEnabled()          # locked while running
    _wait(qapp, lambda: not window.runner.busy)
    for rel in ("a.igz", "Kitchen/b.igz", "Kitchen/Oven/c.igz", "Bath/d.igz"):
        assert (dst / rel).is_file(), rel
    assert window.counter.text() == "4/4"
    assert window.progress.value() == window.progress.maximum() == 4 * ui.STEPS
    assert len(window.outcome.converted) == 4
    assert window.last_log is not None and window.last_log.is_file()
    assert [u.toLocalFile() for u in window.opened] == [str(dst)]
    assert "Converted: 4" in window.state.text()   # the summary stays
    log = window.last_log.read_text(encoding="utf-8")
    assert "unit guessed from each file" in log and "in m" in log


def test_second_run_skips_what_exists(window, tree, qapp):
    src, dst = tree
    _setup(window, src, dst)
    window.open_dest.setChecked(False)
    window.run()
    _wait(qapp, lambda: not window.runner.busy)
    (dst / "Bath" / "d.igz").unlink()
    window.refresh_plan()
    assert window.counter.text() == "0/1"
    assert "3 already converted" in window.state.text()
    window.run()
    _wait(qapp, lambda: not window.runner.busy)
    assert (dst / "Bath" / "d.igz").is_file()
    window.refresh_plan()
    assert "Nothing to convert" in window.state.text()
    assert not window.run_btn.isEnabled()


def test_cancel_stops_after_the_current_file(window, tree, qapp):
    src, dst = tree
    _setup(window, src, dst)
    window.open_dest.setChecked(False)
    window.run()
    window.cancel()
    assert "Stopping" in window.state.text()
    _wait(qapp, lambda: not window.runner.busy)
    done = list(dst.rglob("*.igz"))
    assert len(done) == 1                          # the file under way
    assert window.outcome.cancelled
    assert "Cancelled." in window.state.text()


def test_a_crashed_worker_fails_one_file_and_the_rest_go_on(window, tree,
                                                              qapp):
    if window.mode != "worker":
        pytest.skip("only the stand-alone app has a worker process")
    src, dst = tree
    _setup(window, src, dst)
    window.open_dest.setChecked(False)
    crashed = []

    def kill_once(index, _job):
        if index == 1 and not crashed:
            crashed.append(index)
            window.runner.proc.kill()
    window.runner.started.connect(kill_once)
    window.run()
    _wait(qapp, lambda: not window.runner.busy)
    o = window.outcome
    assert len(o.failed) == 1 and o.failed[0][1]["kind"] == "crash"
    assert len(o.converted) == 3
    assert window.counter.text() == "4/4"
