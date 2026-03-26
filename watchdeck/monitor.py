"""Core monitoring logic — track, check, report."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

from diffgrab import DiffTracker
from markgrab import extract

from watchdeck.guards import MonitorGuards

logger = logging.getLogger(__name__)

DEFAULT_DB_DIR = Path.home() / ".watchdeck"


@dataclass
class CheckResult:
    """Result of checking a single URL."""

    url: str
    changed: bool = False
    added_lines: int = 0
    removed_lines: int = 0
    summary: str = ""
    screenshot_path: str | None = None
    content_warning: str | None = None
    stale_warning: str | None = None
    error: str | None = None


@dataclass
class MonitorReport:
    """Result of a full monitoring run."""

    total_checked: int = 0
    changes_detected: int = 0
    stale_urls: int = 0
    content_warnings: int = 0
    errors: int = 0
    results: list[CheckResult] = field(default_factory=list)
    duration_ms: float = 0.0


class WatchDeck:
    """Web monitoring pipeline.

    Chains QuartzUnit libraries:
    - diffgrab: page change detection + structured diffs
    - markgrab: content extraction for quality checks
    - snapgrab: visual screenshots (optional)
    - agent-action-policy: URL safety policy
    - agent-loop-guard: stale monitoring detection
    - llm-degen-guard: garbage content detection
    """

    def __init__(
        self,
        db_dir: str | Path | None = None,
        stale_threshold: int = 5,
        enable_screenshots: bool = False,
    ) -> None:
        self.db_dir = Path(db_dir) if db_dir else DEFAULT_DB_DIR
        self.db_dir.mkdir(parents=True, exist_ok=True)

        self._tracker = DiffTracker(db_path=self.db_dir / "tracker.db")
        self._guards = MonitorGuards(stale_threshold=stale_threshold)
        self._enable_screenshots = enable_screenshots

    async def add(self, url: str, interval_hours: int = 24) -> tuple[bool, str]:
        """Add a URL to monitor.

        Returns:
            Tuple of (success, message).
        """
        allowed, reason = self._guards.check_url_allowed(url)
        if not allowed:
            return False, reason

        await self._tracker.track(url, interval_hours=interval_hours)
        return True, f"Now monitoring {url} (every {interval_hours}h)"

    async def remove(self, url: str) -> None:
        """Stop monitoring a URL."""
        await self._tracker.untrack(url)
        self._guards.reset_url(url)

    async def check(self, urls: list[str] | None = None) -> MonitorReport:
        """Check monitored URLs for changes.

        Args:
            urls: Specific URLs to check. If None, checks all tracked URLs.
        """
        start = time.monotonic()
        report = MonitorReport()

        # Get changes from diffgrab
        changes = await self._tracker.check()

        if urls:
            changes = [c for c in changes if c.url in urls]

        for change in changes:
            report.total_checked += 1
            result = CheckResult(url=change.url)

            try:
                if change.changed:
                    result.changed = True
                    result.added_lines = change.added_lines
                    result.removed_lines = change.removed_lines
                    result.summary = change.summary
                    report.changes_detected += 1

                    # Extract content and check quality
                    try:
                        extracted = await extract(change.url, max_chars=5_000, timeout=15.0)
                        if extracted.markdown:
                            is_garbage, warning = self._guards.check_content_quality(extracted.markdown)
                            if is_garbage:
                                result.content_warning = warning
                                report.content_warnings += 1
                    except Exception as e:
                        logger.debug(f"Content extraction failed for {change.url}: {e}")

                    # Screenshot on change (optional)
                    if self._enable_screenshots:
                        try:
                            from snapgrab import capture
                            snap = await capture(change.url)
                            result.screenshot_path = str(snap.path)
                        except Exception as e:
                            logger.debug(f"Screenshot failed for {change.url}: {e}")

                # Check for stale monitoring
                is_stale, suggestion = self._guards.check_loop(change.url, change.changed)
                if is_stale:
                    result.stale_warning = suggestion
                    report.stale_urls += 1

            except Exception as e:
                result.error = str(e)
                report.errors += 1

            report.results.append(result)

        report.duration_ms = (time.monotonic() - start) * 1000
        return report

    async def history(self, url: str, count: int = 20) -> list[dict]:
        """Get snapshot history for a URL."""
        snapshots = await self._tracker.history(url, count=count)
        return [
            {
                "id": s.snapshot_id,
                "timestamp": s.timestamp,
                "content_hash": s.content_hash,
                "word_count": s.word_count,
            }
            for s in snapshots
        ]

    async def diff(self, url: str, before_id: int | None = None, after_id: int | None = None) -> dict:
        """Get diff between two snapshots."""
        result = await self._tracker.diff(url, before_id=before_id, after_id=after_id)
        return {
            "url": result.url,
            "changed": result.changed,
            "added_lines": result.added_lines,
            "removed_lines": result.removed_lines,
            "changed_sections": result.changed_sections,
            "summary": result.summary,
            "unified_diff": result.unified_diff,
        }

    async def close(self) -> None:
        await self._tracker.close()
