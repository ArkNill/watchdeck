# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-03-26

### Added
- Core monitoring pipeline: track URLs, detect changes, report results
- Safety guards integration:
  - `agent-action-policy`: block internal/private URL monitoring
  - `agent-loop-guard`: detect stale monitoring patterns
  - `llm-degen-guard`: flag garbage/CAPTCHA content
- CLI with 5 commands: `add`, `remove`, `check`, `history`, `diff`
- Optional screenshot capture via snapgrab on change detection
- Python async API (`WatchDeck` class)
- 28 tests passing
