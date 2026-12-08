# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The converter inside IngeTrazo: converts in IngeTrazo's own process.

An installed IngeTrazo has no Python interpreter to start the stand-alone
app's worker with, so the extension converts in place, the way File ▸
Import does: the importers run on the main thread and report progress,
which keeps the window painting, and the two pure parses IngeTrazo itself
runs on a worker thread (.skp and .stl) run on one here too. Each file
goes into a :class:`core.scene.Scene` of its own, never the open document.

:class:`InProcessRunner` has the signals and methods of
:class:`.runner.Runner`, so the window drives either one.
"""
from __future__ import annotations

import gc
import logging
import time

from PySide6.QtCore import (QEventLoop, QObject, QThread, QTimer, Qt,
                            Signal)
from PySide6.QtWidgets import QApplication

from .convert import attempt, host_info

log = logging.getLogger("ingetrazo.plugins")

#: Seconds between two turns of the event loop during a conversion.
PUMP_INTERVAL = 0.05


class _ThreadJob(QObject):
    """Runs ``job(progress)`` on a worker thread; touches no scene."""
    progressed = Signal(float, str)
    finished = Signal(object, object)          # (result, exception)

    def __init__(self, job) -> None:
        super().__init__()
        self._job = job

    def _progress(self, fraction, text="") -> None:
        self.progressed.emit(float(fraction), str(text))

    def run(self) -> None:
        try:
            result = self._job(self._progress)
        except Exception as exc:  # noqa: BLE001 — handed back to the caller
            self.finished.emit(None, exc)
        else:
            self.finished.emit(result, None)


class _Relay(QObject):
    """Receives the thread's signals on the main thread. A bound method of
    an object living there: a queued connection to a lambda would run in
    the emitting thread."""

    def __init__(self, progress, loop: QEventLoop, out: dict) -> None:
        super().__init__()
        self._progress = progress
        self._loop = loop
        self._out = out

    def on_progress(self, fraction: float, text: str) -> None:
        if self._progress is not None:
            self._progress(fraction, text)

    def on_finished(self, result, exc) -> None:
        self._out["result"] = result
        self._out["exc"] = exc
        self._loop.quit()


def run_in_thread(job, progress=None):
    """``job(progress)`` on a worker thread while a local event loop keeps
    the window alive; returns its result or raises its exception. The
    pattern of IngeTrazo's ``MainWindow._parse_skp_threaded``."""
    thread = QThread()
    worker = _ThreadJob(job)
    worker.moveToThread(thread)
    loop = QEventLoop()
    out: dict = {}
    relay = _Relay(progress, loop, out)
    worker.progressed.connect(relay.on_progress, Qt.QueuedConnection)
    worker.finished.connect(relay.on_finished, Qt.QueuedConnection)
    thread.started.connect(worker.run)
    thread.start()
    loop.exec()
    thread.quit()
    thread.wait()
    worker.deleteLater()
    relay.deleteLater()
    if out.get("exc") is not None:
        raise out["exc"]
    return out.get("result")


class _Capture(logging.Handler):
    """IngeTrazo's warnings during a conversion, for the batch's log."""

    def __init__(self, sink: list) -> None:
        super().__init__(logging.WARNING)
        self._sink = sink
        self.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))

    def emit(self, record) -> None:
        try:
            self._sink.append(self.format(record) + "\n")
        except Exception:  # noqa: BLE001 — never break a conversion for a log line
            self.handleError(record)


class InProcessRunner(QObject):
    """Converts the batch inside IngeTrazo; see :class:`.runner.Runner`."""
    ready = Signal(object)
    started = Signal(int, object)
    progressed = Signal(int, float)
    done = Signal(int, object, object)
    finished = Signal(bool)
    failed = Signal(str)

    def __init__(self, cleaning=None, parent=None) -> None:
        super().__init__(parent)
        #: The Cleaning extension: ``True`` (already loaded by IngeTrazo),
        #: the folder holding it, or ``None``.
        self.cleaning = cleaning
        self.stderr: list[str] = []
        self.hello: dict | None = None
        self._jobs: list = []
        self._options: dict = {}
        self._index = -1
        self._busy = False
        self._cancel = False
        self._last_pump = 0.0

    # ---- the same surface as Runner ---------------------------------------------
    def start(self) -> None:
        """Say what this IngeTrazo can import (on the next turn of the
        event loop, as the worker's answer would come)."""
        QTimer.singleShot(0, self._hello)

    def stop(self) -> None:
        self._cancel = True

    @property
    def busy(self) -> bool:
        return self._busy

    def run(self, jobs, options: dict) -> None:
        self._jobs = list(jobs)
        self._options = dict(options)
        self._options["clean"] = self.cleaning if options.get("clean") else None
        self._index = -1
        self._cancel = False
        self._busy = True
        # The first file starts now, as the worker gets it at once: a
        # Cancel from here on stops after that file, never before it.
        self._next()

    def cancel(self) -> None:
        self._cancel = True

    # ---- inside --------------------------------------------------------------------
    def _hello(self) -> None:
        try:
            self.hello = {"op": "hello", **host_info(self.cleaning)}
        except Exception as exc:  # noqa: BLE001 — shown to the user
            log.exception("batch_converter: cannot list the formats")
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        self.ready.emit(self.hello)

    def _next(self) -> None:
        self._index += 1
        if self._cancel or self._index >= len(self._jobs):
            self._busy = False
            self.finished.emit(self._cancel and self._index < len(self._jobs))
            return
        self.started.emit(self._index, self._jobs[self._index])
        # One turn of the loop first, so "Converting …" is on screen.
        QTimer.singleShot(0, self._convert_current)

    def _progress(self, fraction, _text="") -> None:
        """The importers' progress: the bar moves and, now and then, the
        window gets a turn of the event loop (Cancel stays clickable)."""
        try:
            self.progressed.emit(self._index, max(0.0, min(1.0, float(fraction))))
        except (TypeError, ValueError):
            pass
        now = time.monotonic()
        if now - self._last_pump >= PUMP_INTERVAL:
            self._last_pump = now
            QApplication.processEvents()

    def _offload(self, job):
        return run_in_thread(job, self._progress)

    def _on_error(self, src, text: str) -> None:
        self.stderr.append(f"--- {src}\n{text}")
        # Info, not warning: the capture handler would record it twice.
        log.info("batch_converter: %s failed\n%s", src, text)

    def _convert_current(self) -> None:
        index = self._index
        job = self._jobs[index]
        capture = _Capture(self.stderr)
        root = logging.getLogger()
        root.addHandler(capture)
        try:
            result = attempt(job.src, job.dst, self._options,
                             progress=self._progress, offload=self._offload,
                             on_error=self._on_error)
        finally:
            root.removeHandler(capture)
            gc.collect()                 # the model goes before the next one
        self.done.emit(index, job, {"op": "result", "id": index, **result})
        self._next()
