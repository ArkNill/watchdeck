"""Tests for safety guards."""

import pytest

from watchdeck.guards import MonitorGuards


class TestURLPolicy:
    def setup_method(self):
        self.guards = MonitorGuards()

    def test_allow_https(self):
        allowed, _ = self.guards.check_url_allowed("https://example.com")
        assert allowed

    def test_allow_http(self):
        allowed, _ = self.guards.check_url_allowed("http://example.com")
        assert allowed

    def test_block_localhost(self):
        allowed, reason = self.guards.check_url_allowed("http://localhost:8080")
        assert not allowed
        assert "internal" in reason.lower() or "private" in reason.lower()

    def test_block_127(self):
        allowed, _ = self.guards.check_url_allowed("http://127.0.0.1:3000")
        assert not allowed

    def test_block_192_168(self):
        allowed, _ = self.guards.check_url_allowed("http://192.168.1.1/admin")
        assert not allowed

    def test_block_10_network(self):
        allowed, _ = self.guards.check_url_allowed("http://10.0.0.1/api")
        assert not allowed

    def test_block_172_private(self):
        allowed, _ = self.guards.check_url_allowed("http://172.16.0.1/status")
        assert not allowed

    def test_block_file_url(self):
        allowed, _ = self.guards.check_url_allowed("file:///etc/passwd")
        assert not allowed


class TestLoopDetection:
    def setup_method(self):
        self.guards = MonitorGuards(stale_threshold=3)

    def test_no_stale_on_change(self):
        is_stale, _ = self.guards.check_loop("https://example.com", changed=True)
        assert not is_stale

    def test_stale_after_threshold(self):
        url = "https://example.com/static"
        for _ in range(2):
            is_stale, _ = self.guards.check_loop(url, changed=False)
            assert not is_stale

        is_stale, suggestion = self.guards.check_loop(url, changed=False)
        assert is_stale
        assert "3" in suggestion

    def test_reset_on_change(self):
        url = "https://example.com/page"
        # Build up no-change count
        self.guards.check_loop(url, changed=False)
        self.guards.check_loop(url, changed=False)
        # Change resets
        self.guards.check_loop(url, changed=True)
        # Should not be stale after reset
        is_stale, _ = self.guards.check_loop(url, changed=False)
        assert not is_stale

    def test_independent_urls(self):
        for _ in range(3):
            self.guards.check_loop("https://a.com", changed=False)
        is_stale_a, _ = self.guards.check_loop("https://a.com", changed=False)

        is_stale_b, _ = self.guards.check_loop("https://b.com", changed=False)
        assert is_stale_a
        assert not is_stale_b

    def test_reset_url(self):
        url = "https://example.com/reset"
        for _ in range(3):
            self.guards.check_loop(url, changed=False)
        self.guards.reset_url(url)
        is_stale, _ = self.guards.check_loop(url, changed=False)
        assert not is_stale


class TestContentQuality:
    def setup_method(self):
        self.guards = MonitorGuards()

    def test_empty_content(self):
        is_garbage, _ = self.guards.check_content_quality("")
        assert is_garbage

    def test_too_short(self):
        is_garbage, _ = self.guards.check_content_quality("Access denied")
        assert is_garbage

    def test_normal_content(self):
        content = (
            "This is a normal article about technology trends in 2026. "
            "The rapid advancement of AI has transformed how we build software. "
            "New tools emerge every week, each solving a specific problem in the pipeline. "
            "From data collection to extraction, the ecosystem continues to grow."
        )
        is_garbage, _ = self.guards.check_content_quality(content)
        assert not is_garbage

    def test_degenerate_content(self):
        # Simulate a CAPTCHA/bot page with repetitive content
        content = "Please verify you are human. " * 50
        is_garbage, reason = self.guards.check_content_quality(content)
        assert is_garbage
        assert "degenerate" in reason.lower()
