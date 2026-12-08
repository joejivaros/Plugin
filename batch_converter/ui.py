# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The converter's window (the mockup): source and format, destination,
the import options, progress, estimates, Cancel and Run.

The same window serves the stand-alone app, which converts in a worker
process (:mod:`.runner`), and the extension, which converts inside
IngeTrazo (:mod:`.engine`); it never imports IngeTrazo itself. The
choices are remembered in the settings it is given.
"""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QSettings, QStorageInfo, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QProgressBar, QPushButton, QVBoxLayout, QWidget)

from . import NAME, VERSION, host, report, scan
from .estimate import Estimator, format_bytes
from .sources import BY_KEY, FORMATS, GUESS, UNITS
from .texts import t

#: Steps of the progress bar per file (it moves within a file when the
#: converter says how far it is).
STEPS = 100


def unit_labels() -> dict[str, str]:
    return {GUESS: t("Guessed from each file's size"),
            "m": t("Metres"), "cm": t("Centimetres"), "mm": t("Millimetres"),
            "in": t("Inches"), "ft": t("Feet")}


def simplify_labels() -> dict[str, str]:
    """IngeTrazo's Import STL wording."""
    return {"none": t("No mesh simplification"),
            "principal": t("Merge coplanar triangles on XY, XZ and YZ planes"),
            "all": t("Advanced: merge all coplanar surfaces")}


def format_size(n: float) -> str:
    value, unit = format_bytes(n)
    if unit == "B":
        return t("{n} bytes", n=int(value))
    return f"{value:.0f} {unit}" if value >= 10 else f"{value:.1f} {unit}"


def format_duration(seconds: float | None) -> str:
    if seconds is None:
        return t("calculated after the first file")
    if seconds < 60:
        return t("less than a minute")
    minutes = round(seconds / 60)
    if minutes < 60:
        return t("{n} minutes", n=minutes) if minutes > 1 else t("1 minute")
    hours, rest = divmod(minutes, 60)
    return t("{h} h {m} min", h=hours, m=rest)


def _flag(settings, key: str, default: bool) -> bool:
    return str(settings.value(key, "1" if default else "0")) in ("1", "true")


class ConverterWindow(QWidget):
    """The mockup's window.

    ``root``: the IngeTrazo checkout the stand-alone app's worker imports.
    ``runner_factory(window)``: makes the runner instead of that worker (the
    extension passes one that converts inside IngeTrazo); ``embedded``
    says the window lives inside IngeTrazo."""

    def __init__(self, root: Path | None = None, settings: QSettings | None = None,
                 parent=None, runner_factory=None, embedded: bool = False) -> None:
        super().__init__(parent)
        if parent is not None:
            self.setWindowFlag(Qt.Window, True)     # its own window, not a child
        self.settings = settings or QSettings()
        self.embedded = embedded
        self.setObjectName("batch_converter_window")
        self.setWindowTitle(self._title())
        self.root = root
        self.runner_factory = runner_factory
        self.cleaning_dir = None if embedded else host.find_cleaning(root)
        self.runner = None
        self.plan: scan.Plan | None = None
        self.estimator: Estimator | None = None
        self.outcome: report.Outcome | None = None
        self.last_log: Path | None = None
        self._summary_box = None
        self._options: dict | None = None      # what the batch running was asked
        self._close_when_done = False
        self._started_at = 0.0
        self._replan = QTimer(self, singleShot=True, interval=300)
        self._replan.timeout.connect(self.refresh_plan)
        self._build()
        self._load()
        if root is not None or runner_factory is not None:
            self.start_worker()

    def _title(self, ingetrazo: str | None = None) -> str:
        if self.embedded:
            return f"{t(NAME)} {VERSION}"
        title = t("Batch converter for IngeTrazo")
        if ingetrazo:
            title += "  —  " + t("IngeTrazo {v}", v=ingetrazo)
        return title

    # ---- layout -------------------------------------------------------------------
    def _build(self) -> None:
        grid = QGridLayout(self)
        grid.setColumnStretch(0, 1)
        grid.addWidget(QLabel(t("Sources")), 0, 0)
        self.source = QLineEdit()
        self.source.setPlaceholderText(t("Source"))
        self.source.setToolTip(t("The folder holding the files to convert."))
        self.source.textChanged.connect(self._changed)
        browse_src = QPushButton(t("Browse"))
        browse_src.clicked.connect(lambda _c=False: self._browse(self.source))
        grid.addLayout(self._pair(self.source, browse_src), 1, 0)
        self.format = QComboBox()
        for f in FORMATS:
            self.format.addItem(f.label, f.key)
        self.format.setToolTip(t("The type of file to convert."))
        self.format.currentIndexChanged.connect(self._format_changed)
        grid.addWidget(self.format, 1, 1)
        self.recursive = QCheckBox(t("Include sub-folders"))
        self.recursive.setToolTip(t("Also convert the files in every folder "
                                    "below the source. The destination gets "
                                    "the same folders."))
        self.recursive.toggled.connect(self._changed)
        grid.addWidget(self.recursive, 2, 1)

        grid.addWidget(QLabel(t("Destination")), 2, 0, Qt.AlignBottom)
        self.dest = QLineEdit()
        self.dest.setPlaceholderText(t("Destination"))
        self.dest.setToolTip(t("The folder that receives the .igz files, in "
                               "the same folder structure as the source."))
        self.dest.textChanged.connect(self._changed)
        browse_dst = QPushButton(t("Browse"))
        browse_dst.clicked.connect(lambda _c=False: self._browse(self.dest))
        grid.addLayout(self._pair(self.dest, browse_dst), 3, 0)
        grid.addWidget(QLabel(t("IGZ, IngeTrazo")), 3, 1)

        # The questions IngeTrazo's import dialog asks for this format.
        options = QHBoxLayout()
        self.unit_label = QLabel(t("Unit"))
        self.unit = QComboBox()
        self.unit.currentIndexChanged.connect(self._changed)
        self.simplify_label = QLabel(t("Mesh simplification"))
        self.simplify = QComboBox()
        for key, label in simplify_labels().items():
            self.simplify.addItem(label, key)
        self.faces = QCheckBox(t("Create faces from closed planar outlines"))
        self.faces.setToolTip(t("Slower on big drawings. You can also do it "
                                "later, with the lines selected: Tools ▸ Make "
                                "Faces."))
        for w in (self.unit_label, self.unit, self.simplify_label,
                  self.simplify, self.faces):
            options.addWidget(w)
        options.addStretch(1)
        grid.addLayout(options, 4, 0, 1, 2)

        saving = QHBoxLayout()
        self.thumbnail = QCheckBox(t("Save a picture of the model in each file"))
        self.thumbnail.setToolTip(t("File managers and My Library show it in "
                                    "place of the document icon."))
        saving.addWidget(self.thumbnail)
        saving.addStretch(1)
        self.clean = QCheckBox(t("Clean models after import"))
        saving.addWidget(self.clean)
        grid.addLayout(saving, 5, 0, 1, 2)

        status = QVBoxLayout()
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.counter = QLabel("0/0")
        self.time_label = QLabel("")
        self.space_label = QLabel("")
        self.state = QLabel("")
        self.state.setWordWrap(True)
        status.setSpacing(4)
        for w in (self.progress, self.counter, self.time_label,
                  self.space_label, self.state):
            status.addWidget(w)
        status.addStretch(1)            # the lines stay together, under the bar
        self.open_dest = QCheckBox(t("Open destination when completed"))
        status.addWidget(self.open_dest)
        grid.addLayout(status, 6, 0)
        grid.setRowStretch(6, 1)

        buttons = QVBoxLayout()
        self.cancel_btn = QPushButton(t("Cancel"))
        self.cancel_btn.setToolTip(t("While converting: stop after the "
                                     "current file. Otherwise: close."))
        self.cancel_btn.clicked.connect(lambda _c=False: self.cancel())
        self.run_btn = QPushButton(t("Run"))
        self.run_btn.setDefault(True)
        self.run_btn.clicked.connect(lambda _c=False: self.run())
        buttons.addWidget(self.cancel_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.run_btn)
        grid.addLayout(buttons, 6, 1)
        self.resize(680, 400)

    @staticmethod
    def _pair(edit, button) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(0)
        row.addWidget(edit, 1)
        row.addWidget(button)
        return row

    def _browse(self, edit: QLineEdit) -> None:
        start = edit.text() or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, t("Choose a folder"), start)
        if folder:
            edit.setText(folder)

    # ---- settings -----------------------------------------------------------------
    def _load(self) -> None:
        s = self.settings
        self.source.setText(str(s.value("source", "") or ""))
        self.dest.setText(str(s.value("destination", "") or ""))
        key = str(s.value("format", "skp") or "skp")
        index = self.format.findData(key)
        self.format.setCurrentIndex(index if index >= 0 else 0)
        self.recursive.setChecked(_flag(s, "recursive", True))
        self.open_dest.setChecked(_flag(s, "open_destination", True))
        self.clean.setChecked(_flag(s, "clean", False))
        self.thumbnail.setChecked(_flag(s, "thumbnail", True))
        self.faces.setChecked(_flag(s, "faces", False))
        mode = str(s.value("simplify", "principal") or "principal")
        index = self.simplify.findData(mode)
        self.simplify.setCurrentIndex(index if index >= 0 else 1)
        self._format_changed()

    def _save(self) -> None:
        s = self.settings
        s.setValue("source", self.source.text())
        s.setValue("destination", self.dest.text())
        s.setValue("format", self.format_key())
        s.setValue("recursive", "1" if self.recursive.isChecked() else "0")
        s.setValue("open_destination", "1" if self.open_dest.isChecked() else "0")
        s.setValue("clean", "1" if self.clean.isChecked() else "0")
        s.setValue("thumbnail", "1" if self.thumbnail.isChecked() else "0")
        s.setValue("faces", "1" if self.faces.isChecked() else "0")
        s.setValue("simplify", str(self.simplify.currentData()))
        s.setValue(f"unit/{self.format_key()}", self.unit_key())

    # ---- current choices ------------------------------------------------------------
    def format_key(self) -> str:
        return str(self.format.currentData())

    def unit_key(self) -> str:
        return str(self.unit.currentData())

    def options(self) -> dict:
        """What the runner is asked for, for the current format."""
        fmt = BY_KEY[self.format_key()]
        return {"format": fmt.key,
                "unit": self.unit_key() if fmt.unit_role else "",
                "simplify": (str(self.simplify.currentData())
                             if "simplify" in fmt.options else "principal"),
                "faces": "faces" in fmt.options and self.faces.isChecked(),
                "thumbnail": self.thumbnail.isChecked(),
                "clean": self.clean.isChecked() and self.cleaning_available()}

    def _format_changed(self, *_args) -> None:
        fmt = BY_KEY[self.format_key()]
        labels = unit_labels()
        self.unit.blockSignals(True)
        self.unit.clear()
        if fmt.can_guess_unit:
            self.unit.addItem(labels[GUESS], GUESS)
        for key in UNITS:
            self.unit.addItem(labels[key], key)
        unit = str(self.settings.value(f"unit/{fmt.key}", fmt.default_unit))
        index = self.unit.findData(unit)
        if index < 0:
            index = self.unit.findData(fmt.default_unit)
        self.unit.setCurrentIndex(max(index, 0))
        self.unit.blockSignals(False)
        shown = fmt.unit_role is not None
        self.unit_label.setVisible(shown)
        self.unit.setVisible(shown)
        if fmt.unit_role == "always":
            self.unit_label.setText(t("Unit of the source files"))
            self.unit.setToolTip(
                t("These files do not record their unit. Guessed: a file too "
                  "big to be in metres is read in centimetres or millimetres, "
                  "any other in metres.") if fmt.can_guess_unit else
                t("These files do not record their unit."))
        elif fmt.unit_role == "fallback":
            self.unit_label.setText(t("Unit when a drawing does not say"))
            self.unit.setToolTip(t("Each drawing's unit is measured from its "
                                   "content; this one is used when it cannot "
                                   "be told."))
        self.simplify_label.setVisible("simplify" in fmt.options)
        self.simplify.setVisible("simplify" in fmt.options)
        self.faces.setVisible("faces" in fmt.options)
        self._changed()

    def _changed(self, *_args) -> None:
        if self.runner is None or not self.runner.busy:
            self._replan.start()

    # ---- the plan --------------------------------------------------------------------
    def _folders(self) -> tuple[Path | None, Path | None]:
        src = Path(self.source.text()).expanduser() if self.source.text().strip() else None
        dst = Path(self.dest.text()).expanduser() if self.dest.text().strip() else None
        return src, dst

    def refresh_plan(self) -> None:
        """Count the files to convert and estimate the space, before Run.
        Never while a batch runs: its progress and estimates live here."""
        if self.runner is not None and self.runner.busy:
            return
        src, dst = self._folders()
        self.plan = None
        if src is None or not src.is_dir():
            self._show_idle(t("Choose the folder holding the files to convert."))
            return
        if dst is None:
            self._show_idle(t("Choose the destination folder."))
            return
        fmt = BY_KEY[self.format_key()]
        self.plan = scan.make_plan(src, dst, fmt.extensions,
                                   self.recursive.isChecked())
        self.estimator = Estimator([j.size for j in self.plan.jobs],
                                   prior_ratio=fmt.size_ratio)
        total = len(self.plan.jobs)
        self.progress.setRange(0, max(total, 1) * STEPS)
        self.progress.setValue(0)
        self.counter.setText(f"0/{total}")
        if total:
            self._show_estimates()
        else:
            self.time_label.setText("")
            self.space_label.setText("")
        if not total and not self.plan.existing:
            self.state.setText(t("No {fmt} file in this folder.", fmt=fmt.label))
        elif not total:
            self.state.setText(t("Nothing to convert: all {n} files are already "
                                 "converted.", n=len(self.plan.existing)))
        elif self.plan.existing:
            self.state.setText(t("{n} already converted: they are skipped.",
                                 n=len(self.plan.existing)))
        else:
            self.state.setText("")
        self._update_buttons()

    def _show_idle(self, text: str) -> None:
        self.counter.setText("0/0")
        self.progress.setValue(0)
        self.time_label.setText("")
        self.space_label.setText("")
        self.state.setText(text)
        self._update_buttons()

    def _show_estimates(self) -> None:
        est = self.estimator
        if est is None:
            return
        self.time_label.setText(t("Estimated time: {time}",
                                  time=format_duration(est.seconds_remaining())))
        text = t("Space needed at destination: {size}",
                 size=format_size(est.space_needed()))
        free = self._free_space()
        if free is not None:
            text += "  " + t("({size} free)", size=format_size(free))
        self.space_label.setText(text)

    def _free_space(self) -> int | None:
        """Bytes free on the destination's disk (its first existing
        folder), or ``None``."""
        _src, dst = self._folders()
        probe = dst
        while probe is not None and not probe.exists():
            probe = probe.parent if probe.parent != probe else None
        if probe is None:
            return None
        storage = QStorageInfo(str(probe))
        if not storage.isValid() or not storage.isReady():
            return None
        return int(storage.bytesAvailable())

    # ---- the runner --------------------------------------------------------------------
    def start_worker(self) -> None:
        if self.runner_factory is not None:
            self.runner = self.runner_factory(self)
        else:
            from .runner import Runner
            self.runner = Runner(self.root, self.cleaning_dir, self)
        self.runner.ready.connect(self._on_ready)
        self.runner.started.connect(self._on_started)
        self.runner.progressed.connect(self._on_progressed)
        self.runner.done.connect(self._on_done)
        self.runner.finished.connect(self._on_finished)
        self.runner.failed.connect(self._on_failed)
        self.runner.start()
        self.state.setText(t("Starting the converter…"))
        self._update_buttons()

    def _on_ready(self, hello: dict) -> None:
        if self.runner.busy:
            # A worker restarted after a crash, in the middle of the batch:
            # same IngeTrazo, same formats. Counting the files again now
            # would reset the progress and the estimates.
            return
        reasons = hello.get("formats") or {}
        model = self.format.model()
        for i in range(self.format.count()):
            reason = reasons.get(self.format.itemData(i))
            item = model.item(i)
            item.setEnabled(reason is None)
            item.setToolTip(t("Not available: {why}", why=reason) if reason else "")
        if not model.item(self.format.currentIndex()).isEnabled():
            for i in range(self.format.count()):
                if model.item(i).isEnabled():
                    self.format.setCurrentIndex(i)
                    break
        cleaning = hello.get("cleaning")
        self.clean.setToolTip(
            t("Clean each model with the Cleaning extension {v} (its default "
              "options) before saving it.", v=cleaning) if cleaning else
            t("Install the Cleaning extension in IngeTrazo to use this."))
        if not cleaning:
            self.clean.setChecked(False)
        self.setWindowTitle(self._title(hello.get("ingetrazo", "?")))
        self.refresh_plan()

    def _on_failed(self, why: str) -> None:
        QMessageBox.critical(self, t(NAME), t("The converter could not run: {why}",
                                              why=why))
        self._update_buttons()

    # ---- run / cancel ---------------------------------------------------------------
    def _update_buttons(self) -> None:
        busy = self.runner is not None and self.runner.busy
        # No plan yet (just finished): Run counts the files again itself.
        ready = (self.runner is not None and self.runner.hello is not None
                 and (self.plan is None or bool(self.plan.jobs)))
        self.run_btn.setEnabled(ready and not busy)
        for w in (self.source, self.dest, self.format, self.recursive, self.unit,
                  self.simplify, self.faces, self.thumbnail):
            w.setEnabled(not busy)
        self.clean.setEnabled(not busy and self.cleaning_available())

    def cleaning_available(self) -> bool:
        hello = self.runner.hello if self.runner is not None else None
        return bool(hello and hello.get("cleaning"))

    def run(self) -> bool:
        """Start the batch. Returns False when it did not start."""
        self._replan.stop()             # a count still pending from typing
        self.refresh_plan()
        if self.plan is None or not self.plan.jobs or self.runner is None:
            return False
        src, dst = self._folders()
        try:
            dst.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(self, t(NAME), t("Cannot create the destination "
                                                  "folder: {why}", why=exc))
            return False
        need, free = self.estimator.space_needed(), self._free_space()
        if free is not None and need > free:
            answer = QMessageBox.question(
                self, t(NAME),
                t("The destination may need {need} but only {free} is free. "
                  "Convert anyway?", need=format_size(need), free=format_size(free)))
            if answer != QMessageBox.Yes:
                return False
        self._save()
        self._close_when_done = False
        self.outcome = report.Outcome(existing=list(self.plan.existing))
        self._started_at = time.monotonic()
        self.runner.stderr.clear()
        self._options = self.options()
        self.runner.run(self.plan.jobs, self._options)
        self._update_buttons()
        return True

    def cancel(self) -> None:
        if self.runner is not None and self.runner.busy:
            self.runner.cancel()
            self.state.setText(t("Stopping after the current file…"))
            self.cancel_btn.setEnabled(False)
        else:
            self.close()

    def _on_started(self, index: int, job) -> None:
        src, _dst = self._folders()
        try:
            name = str(job.src.relative_to(src))
        except ValueError:
            name = job.src.name
        if not self.cancel_btn.isEnabled():
            return                       # "Stopping…" stays on screen
        self.state.setText(t("Converting {name}…", name=name))

    def _on_progressed(self, index: int, fraction: float) -> None:
        self.progress.setValue(int((index + fraction) * STEPS))

    def _on_done(self, index: int, job, result: dict) -> None:
        self.outcome.add(job, result)
        if result.get("ok"):
            self.estimator.record(result.get("in_bytes", job.size),
                                  result.get("out_bytes", 0),
                                  result.get("seconds", 0.0))
        else:
            self.estimator.record_failure()
        done = self.estimator.processed
        self.progress.setValue(done * STEPS)
        self.counter.setText(f"{done}/{len(self.plan.jobs)}")
        self._show_estimates()

    def _log_settings(self) -> dict:
        hello = self.runner.hello or {}
        opts = self._options or self.options()
        fmt = BY_KEY[opts["format"]]
        unit = opts.get("unit") or ""
        return {"app": f"{NAME} {VERSION}" + (" (extension)" if self.embedded else ""),
                "ingetrazo": hello.get("ingetrazo"),
                "format": fmt.label,
                "unit": "guessed from each file" if unit == GUESS else unit,
                "simplify": opts["simplify"] if "simplify" in fmt.options else "",
                "faces": ("yes" if opts["faces"] else "no") if "faces" in fmt.options else "",
                "thumbnail": opts.get("thumbnail"),
                "recursive": self.recursive.isChecked(),
                "cleaning": (f"Cleaning {hello.get('cleaning')}"
                             if opts.get("clean") else "")}

    def _on_finished(self, cancelled: bool) -> None:
        self.outcome.cancelled = cancelled
        src, dst = self._folders()
        try:
            self.last_log = report.write(self.outcome, self._log_settings(), src,
                                         dst, "".join(self.runner.stderr))
        except OSError:
            self.last_log = None
        self.cancel_btn.setEnabled(True)
        self._update_buttons()
        self._summary(cancelled)
        if self.open_dest.isChecked() and dst is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(dst)))
        # The summary stays on screen; the plan is counted again when a
        # choice changes or on the next Run (which skips what is done now).
        self.plan = None
        if self._close_when_done:
            self.close()

    def _summary(self, cancelled: bool) -> None:
        o = self.outcome
        lines = [t("Converted: {n} ({size})", n=len(o.converted),
                   size=format_size(o.written_bytes))]
        if o.failed:
            lines.append(t("Failed: {n}", n=len(o.failed)))
        if o.empty:
            lines.append(t("No geometry (nothing written): {n}", n=len(o.empty)))
        if o.existing:
            lines.append(t("Already converted: {n}", n=len(o.existing)))
        if cancelled:
            lines.insert(0, t("Cancelled."))
        if self.last_log is not None:
            lines.append(t("Log: {path}", path=str(self.last_log)))
        text = "\n".join(lines)
        self.state.setText(text)
        box = QMessageBox(QMessageBox.Warning if o.failed else QMessageBox.Information,
                          t(NAME), text, QMessageBox.Ok, self)
        if o.failed:
            box.setDetailedText("\n".join(f"{j.src.name}: {r.get('error', '?')}"
                                          for j, r in o.failed))
        box.setObjectName("batch_converter_summary")
        box.open()
        self._summary_box = box

    def closeEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self.runner is not None and self.runner.busy:
            answer = QMessageBox.question(
                self, t(NAME), t("A conversion is running. Stop after the current "
                                 "file and close?"))
            if answer == QMessageBox.Yes:
                self._close_when_done = True
                self.cancel()
            event.ignore()
            return
        self._save()
        if self.runner is not None and not self.embedded:
            self.runner.stop()           # the worker process goes with the app
        event.accept()
