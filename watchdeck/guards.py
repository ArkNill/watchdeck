"""Safety guards — URL policy, loop detection, content quality checks."""

from __future__ import annotations

import logging

from action_policy import PolicyEngine, Action
from loop_guard import LoopGuard, Action as LoopAction
from degen_guard import DegenGuard

logger = logging.getLogger(__name__)

# Block monitoring of internal/private URLs
_MONITOR_POLICY = {
    "policies": [
        {
            "name": "block-internal-urls",
            "match": {
                "tool": "monitor",
                "args_pattern": r"(localhost|127\.0\.0\.1|192\.168\.|10\.\d+\.|172\.(1[6-9]|2\d|3[01])\.)",
            },
            "action": "deny",
            "reason": "Cannot monitor internal/private network URLs",
        },
        {
            "name": "block-file-urls",
            "match": {
                "tool": "monitor",
                "args_pattern": r"file://",
            },
            "action": "deny",
            "reason": "Cannot monitor local file URLs",
        },
        {
            "name": "allow-https",
            "match": {
                "tool": "monitor",
                "args_pattern": r"https?://",
            },
            "action": "approve",
        },
    ]
}


class MonitorGuards:
    """Safety guards for web monitoring.

    Integrates three QuartzUnit guard libraries:
    - agent-action-policy: blocks monitoring of internal/dangerous URLs
    - agent-loop-guard: detects when a URL is checked too frequently without changes
    - llm-degen-guard: detects garbage/CAPTCHA content from bot detection
    """

    def __init__(
        self,
        stale_threshold: int = 5,
        degen_score_threshold: float = 0.50,
    ) -> None:
        self._policy = PolicyEngine.from_dict(_MONITOR_POLICY)
        self._loop_guard = LoopGuard(
            window_size=20,
            similarity_threshold=0.90,
        )
        self._degen_guard_threshold = degen_score_threshold
        self._stale_threshold = stale_threshold
        self._no_change_counts: dict[str, int] = {}

    def check_url_allowed(self, url: str) -> tuple[bool, str]:
        """Check if a URL is allowed to be monitored.

        Returns:
            Tuple of (allowed, reason).
        """
        decision = self._policy.evaluate(tool="monitor", args={"url": url})
        if decision.denied:
            return False, decision.reason or "URL blocked by policy"
        return True, ""

    def check_loop(self, url: str, changed: bool) -> tuple[bool, str]:
        """Check if monitoring a URL has become a stale loop.

        Tracks consecutive no-change checks. If a URL hasn't changed
        for `stale_threshold` consecutive checks, suggests reducing frequency.

        Returns:
            Tuple of (is_stale, suggestion).
        """
        if changed:
            self._no_change_counts[url] = 0
            return False, ""

        self._no_change_counts[url] = self._no_change_counts.get(url, 0) + 1
        count = self._no_change_counts[url]

        # Also feed to loop guard for pattern detection
        decision = self._loop_guard.check(
            tool="check_url",
            args={"url": url, "result": "no_change"},
            output=f"no_change_{count}",
        )

        if count >= self._stale_threshold:
            return True, f"URL unchanged for {count} consecutive checks — consider reducing frequency"

        if decision.is_loop:
            return True, f"Loop pattern detected: {decision.reason}"

        return False, ""

    def check_content_quality(self, content: str) -> tuple[bool, str]:
        """Check if extracted content is garbage (bot detection, CAPTCHA, etc.).

        Returns:
            Tuple of (is_garbage, reason).
        """
        if not content or len(content) < 20:
            return True, "Content too short — possible bot detection or empty page"

        report = DegenGuard.check(content)
        if report.is_degenerate:
            return True, (
                f"Content appears degenerate (score={report.composite_score:.2f}) "
                f"— possible CAPTCHA or anti-bot page"
            )

        return False, ""

    def reset_url(self, url: str) -> None:
        """Reset tracking state for a URL."""
        self._no_change_counts.pop(url, None)
