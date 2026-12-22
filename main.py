#!/usr/bin/env python3
"""Entry point for Sadovix — Smart Voice & Vision AI Desktop Agent for Linux."""

from __future__ import annotations

import os
import signal
import sys

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from core.config import ConfigManager
from ui.floating_pill import FloatingPillWindow


def main() -> None:
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    config = ConfigManager()
    win = FloatingPillWindow(config)
    win.connect("destroy", Gtk.main_quit)
    Gtk.main()


if __name__ == "__main__":
    main()
