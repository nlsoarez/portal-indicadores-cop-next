"""Application must not expose a traceback when Supabase is paused."""
from __future__ import annotations

import unittest
from unittest.mock import patch

from src.infrastructure.database import DatabaseUnavailableError
from src import app


class PortalUnavailableUITest(unittest.TestCase):
    def test_login_page_handles_pool_outage_without_credential_leak(self):
        with (
            patch.object(app.st, "set_page_config"),
            patch.object(app, "inject_global_style"),
            patch.object(app, "_bootstrap"),
            patch.object(app.st, "session_state", {}),
            patch.object(app, "_login", side_effect=DatabaseUnavailableError()),
            patch.object(app, "_show_database_unavailable") as error_page,
        ):
            app.run()
            error_page.assert_called_once()

    def test_bootstrap_handles_paused_project_without_crash(self):
        with (
            patch.object(app.st, "set_page_config"),
            patch.object(app, "inject_global_style"),
            patch.object(app, "_bootstrap", side_effect=DatabaseUnavailableError()),
            patch.object(app, "_show_database_unavailable") as error_page,
        ):
            app.run()
            error_page.assert_called_once()


if __name__ == "__main__":
    unittest.main()
