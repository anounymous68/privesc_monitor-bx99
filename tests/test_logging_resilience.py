"""Logging must survive an unwritable log directory.

Under systemd the log directory is normally provisioned by LogsDirectory=argus,
but if it is missing/read-only (e.g. a misconfigured deployment or a read-only
mount), ARGUS must log an error and keep running with console/journal logging
instead of crashing on startup.
"""

from __future__ import annotations

import logging
import unittest
from logging.handlers import RotatingFileHandler
from unittest import mock

import logging_channels
import main


def _has_rotating(logger: logging.Logger) -> bool:
    return any(isinstance(h, RotatingFileHandler) for h in logger.handlers)


def _has_stream_only(logger: logging.Logger) -> bool:
    return bool(logger.handlers) and all(
        isinstance(h, logging.StreamHandler) and not isinstance(h, RotatingFileHandler)
        for h in logger.handlers
    )


class TestUnwritableLogDir(unittest.TestCase):
    def tearDown(self) -> None:
        logging.getLogger().handlers.clear()
        for name in ("argus.detectors", "argus.exploit", "argus.db"):
            logging.getLogger(name).handlers.clear()

    def test_main_setup_logging_survives_unwritable_dir(self) -> None:
        config = {
            "logging": {
                "file": "/var/log/argus/privesc_monitor.log",
                "channels_to_console": False,
            }
        }
        # Simulate an unwritable log directory: opening any rotating file raises.
        with mock.patch(
            "main.RotatingFileHandler",
            side_effect=OSError("Read-only file system"),
        ), mock.patch(
            "logging_channels.RotatingFileHandler",
            side_effect=OSError("Read-only file system"),
        ):
            # Must not raise.
            main.setup_logging(config)

        root = logging.getLogger()
        # A console handler survives; no rotating file handler was attached.
        self.assertTrue(
            any(isinstance(h, logging.StreamHandler) for h in root.handlers)
        )
        self.assertFalse(_has_rotating(root))

    def test_channel_logging_falls_back_to_console(self) -> None:
        config = {
            "logging": {
                "channels_to_console": True,
                "channels": {
                    "detectors": {"file": "/var/log/argus/detectors.log"},
                    "exploit": {"file": "/var/log/argus/exploit.log"},
                    "db": {"file": "/var/log/argus/db.log"},
                },
            }
        }
        with mock.patch(
            "logging_channels.RotatingFileHandler",
            side_effect=OSError("Read-only file system"),
        ):
            paths = logging_channels.setup_channel_logging(config, level=logging.INFO)

        # No file paths returned because every file open failed.
        self.assertEqual(paths, {})
        # Each channel logger still exists and logs to the console only.
        for channel in ("detectors", "exploit", "db"):
            lg = logging_channels.get_channel_logger(channel)
            self.assertTrue(_has_stream_only(lg))

    def test_channel_logging_raises_nothing_and_still_logs(self) -> None:
        config = {"logging": {"channels_to_console": False, "channels": {}}}
        with mock.patch(
            "logging_channels.RotatingFileHandler",
            side_effect=OSError("Read-only file system"),
        ):
            logging_channels.setup_channel_logging(config, level=logging.INFO)

        # Logging a finding-style message must not raise even with no file handler.
        logging_channels.log_db_event("integrity chain OK")


if __name__ == "__main__":
    unittest.main()
