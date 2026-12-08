# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""Drives the conversion worker from the stand-alone app's window (Qt, no
IngeTrazo import). Inside IngeTrazo, :class:`.engine.InProcessRunner`
takes its place with the same signals and methods.

One job is sent at a time; the next goes when the answer comes, so Cancel
simply sends no more ("stop after the current file"). If the worker dies
in the middle of a file (an importer crash), that file is reported failed
and a fresh worker carries on with the rest.
"""
from __future__ import annotations

import json
import sys

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

from .host import APP_DIR


class Runner(QObject):
    #: The worker's ``hello`` answer (IngeTrazo version, formats, Cleaning).
    ready = Signal(object)
    #: ``(index, job)`` when a file is sent.
    started = Signal(int, object)
    #: ``(index, fraction)`` within a file (not sent by the worker).
    progressed = Signal(int, float)
    #: ``(index, job, result dict)`` for each file, success or failure.
    done = Signal(int, object, object)
    #: ``cancelled`` when the batch ends.
    finished = Signal(bool)
    #: The worker could not start or keeps dying; the message says why.
    failed = Signal(str)

    def __init__(self, root, cleaning=None, parent=None) -> None:
        super().__init__(parent)
        self.root = str(root)
        self.cleaning = str(cleaning) if cleaning else None
        self.proc: QProcess | None = None
        #: What the converter printed: IngeTrazo's messages, tracebacks.
        self.stderr: list[str] = []
        self.hello: dict | None = None
        self._buffer = b""
        self._jobs: list = []
        self._options: dict = {}
        self._index = -1
        self._busy = False
        self._cancel = False
        self._restarts = 0

    # ---- the worker process -------------------------------------------------------
    def start(self) -> None:
        """Start the worker and ask it hello."""
        proc = QProcess(self)
        proc.setWorkingDirectory(str(APP_DIR))
        env = QProcessEnvironment.systemEnvironment()
        env.insert("QT_QPA_PLATFORM", "offscreen")
        env.insert("PYTHONUNBUFFERED", "1")
        proc.setProcessEnvironment(env)
        args = ["-m", "batch_converter.worker", "--ingetrazo", self.root]
        if self.cleaning:
            args += ["--cleaning", self.cleaning]
        proc.readyReadStandardOutput.connect(self._on_stdout)
        proc.readyReadStandardError.connect(self._on_stderr)
        proc.finished.connect(self._on_exit)
        proc.errorOccurred.connect(self._on_error)
        self.proc = proc
        self._buffer = b""
        proc.start(sys.executable, args)
        self._send({"op": "hello"})

    def stop(self) -> None:
        """End the worker (after the window closes)."""
        if self.proc is not None and self.proc.state() != QProcess.NotRunning:
            self._send({"op": "quit"})
            self.proc.closeWriteChannel()
            if not self.proc.waitForFinished(3000):
                self.proc.kill()
                self.proc.waitForFinished(1000)

    def _send(self, msg: dict) -> None:
        if self.proc is not None:
            self.proc.write((json.dumps(msg) + "\n").encode("utf-8"))

    # ---- the batch ------------------------------------------------------------------
    @property
    def busy(self) -> bool:
        return self._busy

    def run(self, jobs, options: dict) -> None:
        """Convert ``jobs`` (:class:`.scan.Job`) one after the other.
        ``options``: ``format``, ``unit``, ``simplify``, ``faces``,
        ``thumbnail`` and ``clean`` (a bool: use the Cleaning extension)."""
        self._jobs = list(jobs)
        self._options = dict(options)
        self._options["clean"] = self.cleaning if options.get("clean") else None
        self._index = -1
        self._cancel = False
        self._busy = True
        self._restarts = 0
        self._next()

    def cancel(self) -> None:
        """Stop after the file being converted."""
        self._cancel = True

    def _next(self) -> None:
        self._index += 1
        if self._cancel or self._index >= len(self._jobs):
            self._busy = False
            self.finished.emit(self._cancel and self._index < len(self._jobs))
            return
        job = self._jobs[self._index]
        self.started.emit(self._index, job)
        self._send({**self._options, "op": "convert", "id": self._index,
                    "src": str(job.src), "dst": str(job.dst)})

    # ---- answers ----------------------------------------------------------------------
    def _on_stdout(self) -> None:
        self._buffer += bytes(self.proc.readAllStandardOutput())
        while b"\n" in self._buffer:
            line, self._buffer = self._buffer.split(b"\n", 1)
            try:
                msg = json.loads(line.decode("utf-8"))
            except ValueError:
                continue
            self._dispatch(msg)

    def _dispatch(self, msg: dict) -> None:
        op = msg.get("op")
        if op == "hello":
            self.hello = msg
            self.ready.emit(msg)
        elif op == "result" and self._busy and msg.get("id") == self._index:
            self.done.emit(self._index, self._jobs[self._index], msg)
            self._next()

    def _on_stderr(self) -> None:
        text = bytes(self.proc.readAllStandardError()).decode("utf-8", "replace")
        self.stderr.append(text)

    def _on_error(self, error) -> None:
        if error == QProcess.FailedToStart:
            self._busy = False
            self.failed.emit(f"cannot start {sys.executable}")

    def _on_exit(self, code, _status) -> None:
        if not self._busy:
            return
        # Died in the middle of a file: that file failed, the rest go on.
        job = self._jobs[self._index]
        self.done.emit(self._index, job, {
            "op": "result", "id": self._index, "ok": False, "kind": "crash",
            "error": f"the converter stopped unexpectedly (exit code {code})"})
        self._restarts += 1
        if self._restarts > 5:
            self._busy = False
            self.failed.emit("the converter keeps stopping; see the log")
            self.finished.emit(True)
            return
        self.start()
        self._next()
