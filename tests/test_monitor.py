"""Tests for the monitor pipeline."""

import pytest
from pathlib import Path

from watchdeck.monitor import WatchDeck, CheckResult, MonitorReport


class TestWatchDeckInit:
    def test_creates_db_dir(self, tmp_path):
        db_dir = tmp_path / "test_watchdeck"
        deck = WatchDeck(db_dir=db_dir)
        assert db_dir.exists()
        asyncio_run_close(deck)

    def test_default_db_dir(self):
        deck = WatchDeck()
        assert deck.db_dir.name == ".watchdeck"
        asyncio_run_close(deck)


class TestWatchDeckAdd:
    @pytest.mark.asyncio
    async def test_add_valid_url(self, tmp_path):
        deck = WatchDeck(db_dir=tmp_path / "wd")
        success, msg = await deck.add("https://example.com")
        assert success
        assert "monitoring" in msg.lower()
        await deck.close()

    @pytest.mark.asyncio
    async def test_block_localhost(self, tmp_path):
        deck = WatchDeck(db_dir=tmp_path / "wd")
        success, msg = await deck.add("http://localhost:8080")
        assert not success
        assert "blocked" in msg.lower() or "internal" in msg.lower() or "private" in msg.lower()
        await deck.close()

    @pytest.mark.asyncio
    async def test_block_private_ip(self, tmp_path):
        deck = WatchDeck(db_dir=tmp_path / "wd")
        success, _ = await deck.add("http://192.168.1.1/admin")
        assert not success
        await deck.close()

    @pytest.mark.asyncio
    async def test_add_with_interval(self, tmp_path):
        deck = WatchDeck(db_dir=tmp_path / "wd")
        success, msg = await deck.add("https://example.com", interval_hours=12)
        assert success
        assert "12h" in msg
        await deck.close()


class TestWatchDeckCheck:
    @pytest.mark.asyncio
    async def test_check_empty(self, tmp_path):
        deck = WatchDeck(db_dir=tmp_path / "wd")
        report = await deck.check()
        assert isinstance(report, MonitorReport)
        assert report.total_checked == 0
        await deck.close()


class TestCheckResult:
    def test_default_values(self):
        result = CheckResult(url="https://example.com")
        assert result.url == "https://example.com"
        assert not result.changed
        assert result.added_lines == 0
        assert result.removed_lines == 0
        assert result.summary == ""
        assert result.screenshot_path is None
        assert result.content_warning is None
        assert result.stale_warning is None
        assert result.error is None

    def test_changed_result(self):
        result = CheckResult(
            url="https://example.com",
            changed=True,
            added_lines=5,
            removed_lines=2,
            summary="5 lines added, 2 removed",
        )
        assert result.changed
        assert result.added_lines == 5


class TestMonitorReport:
    def test_default_values(self):
        report = MonitorReport()
        assert report.total_checked == 0
        assert report.changes_detected == 0
        assert report.stale_urls == 0
        assert report.content_warnings == 0
        assert report.errors == 0
        assert report.results == []

    def test_accumulate_results(self):
        report = MonitorReport()
        report.results.append(CheckResult(url="https://a.com", changed=True))
        report.results.append(CheckResult(url="https://b.com", changed=False))
        assert len(report.results) == 2


def asyncio_run_close(deck):
    """Helper to close deck synchronously in non-async tests."""
    import asyncio
    asyncio.run(deck.close())
