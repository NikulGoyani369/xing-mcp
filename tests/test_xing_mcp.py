"""Unit tests for xing-mcp helpers, browser config, and safety previews."""

from __future__ import annotations

import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from xing_mcp.browser import XingBrowserManager
from xing_mcp.selectors import first_visible, safe_text, search_jobs_url, search_people_url
from xing_mcp.server import xing_create_post, xing_reply_message


class TestSelectors(unittest.TestCase):
    def test_search_people_url_encodes_query(self) -> None:
        self.assertEqual(
            search_people_url("Python developer"),
            "https://www.xing.com/search/members?keywords=Python+developer",
        )

    def test_search_jobs_url_with_and_without_location(self) -> None:
        self.assertEqual(
            search_jobs_url("Test Engineer"),
            "https://www.xing.com/jobs/search?keywords=Test+Engineer",
        )
        self.assertEqual(
            search_jobs_url("Test Engineer", "Berlin"),
            "https://www.xing.com/jobs/search?keywords=Test+Engineer&location=Berlin",
        )


class TestAsyncSelectors(unittest.IsolatedAsyncioTestCase):
    async def test_safe_text_normalizes_whitespace_and_handles_errors(self) -> None:
        loc = MagicMock()
        loc.inner_text = AsyncMock(return_value="  Hello   XING \n  World  ")
        self.assertEqual(await safe_text(loc), "Hello XING World")

        failing_loc = MagicMock()
        failing_loc.inner_text = AsyncMock(side_effect=RuntimeError("detached"))
        self.assertEqual(await safe_text(failing_loc), "")

    async def test_first_visible_returns_first_matching_locator(self) -> None:
        hidden = MagicMock()
        hidden.is_visible = AsyncMock(return_value=False)
        visible = MagicMock()
        visible.is_visible = AsyncMock(return_value=True)

        def make_locator(sel: str):
            wrapper = MagicMock()
            wrapper.first = visible if sel == "h1" else hidden
            return wrapper

        page = MagicMock()
        page.locator = MagicMock(side_effect=make_locator)

        found = await first_visible(page, ["[data-testid='missing']", "h1"], timeout_ms=100)
        self.assertIs(found, visible)


class TestBrowserManager(unittest.TestCase):
    def test_headless_env_flag(self) -> None:
        with patch.dict(os.environ, {"XING_MCP_HEADLESS": "false"}):
            mgr = XingBrowserManager()
            self.assertTrue(mgr.force_headed)

        with patch.dict(os.environ, {"XING_MCP_HEADLESS": "true"}):
            mgr = XingBrowserManager()
            self.assertFalse(mgr.force_headed)


class TestSafetyPreviews(unittest.IsolatedAsyncioTestCase):
    async def test_create_post_preview_and_empty_validation(self) -> None:
        with self.assertRaises(ValueError):
            await xing_create_post("   ", confirm=False)

        preview = await xing_create_post("  Hello XING!  ", confirm=False)
        self.assertEqual(preview["status"], "preview")
        self.assertEqual(preview["character_count"], 11)
        self.assertEqual(preview["post_content"], "Hello XING!")

    async def test_reply_message_empty_validation(self) -> None:
        with self.assertRaises(ValueError):
            await xing_reply_message("   ", confirm=False)
