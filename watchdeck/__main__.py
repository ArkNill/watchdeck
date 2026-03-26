"""CLI entry point."""

import asyncio
import sys

import click
from rich.console import Console
from rich.table import Table

from watchdeck import __version__
from watchdeck.monitor import WatchDeck

console = Console()


@click.group()
@click.version_option(__version__, prog_name="watchdeck")
def main():
    """watchdeck — Web monitoring with visual diffs and safety guards."""


@main.command()
@click.argument("url")
@click.option("--interval", "-i", default=24, help="Check interval in hours (default: 24)")
def add(url, interval):
    """Add a URL to monitor."""
    deck = WatchDeck()
    success, message = asyncio.run(deck.add(url, interval_hours=interval))
    if success:
        console.print(f"[green]{message}[/green]")
    else:
        console.print(f"[red]Blocked:[/red] {message}")
    asyncio.run(deck.close())


@main.command()
@click.argument("url")
def remove(url):
    """Stop monitoring a URL."""
    deck = WatchDeck()
    asyncio.run(deck.remove(url))
    console.print(f"[yellow]Stopped monitoring {url}[/yellow]")
    asyncio.run(deck.close())


@main.command()
@click.option("--url", "-u", multiple=True, help="Specific URLs to check (default: all)")
@click.option("--screenshots", "-s", is_flag=True, help="Capture screenshots on change")
def check(url, screenshots):
    """Check monitored URLs for changes."""
    deck = WatchDeck(enable_screenshots=screenshots)
    report = asyncio.run(deck.check(urls=list(url) if url else None))

    if not report.results:
        console.print("[dim]No tracked URLs. Use `watchdeck add <url>` first.[/dim]")
        asyncio.run(deck.close())
        return

    table = Table(title=f"Monitor Check ({report.total_checked} URLs, {report.duration_ms:.0f}ms)")
    table.add_column("URL", style="cyan", max_width=50)
    table.add_column("Status")
    table.add_column("Changes")
    table.add_column("Warnings", style="yellow")

    for r in report.results:
        status = "[green]CHANGED[/green]" if r.changed else "[dim]unchanged[/dim]"
        changes = f"+{r.added_lines}/-{r.removed_lines}" if r.changed else ""
        warnings = []
        if r.content_warning:
            warnings.append(f"content: {r.content_warning[:40]}")
        if r.stale_warning:
            warnings.append(f"stale: {r.stale_warning[:40]}")
        if r.error:
            warnings.append(f"error: {r.error[:40]}")
        table.add_row(r.url[:50], status, changes, "; ".join(warnings) or "")

    console.print(table)

    if report.changes_detected:
        console.print(f"\n[green]{report.changes_detected} changes detected[/green]")
    if report.stale_urls:
        console.print(f"[yellow]{report.stale_urls} stale URLs (consider reducing frequency)[/yellow]")

    asyncio.run(deck.close())


@main.command()
@click.argument("url")
@click.option("--count", "-n", default=20, help="Number of snapshots")
def history(url, count):
    """Show snapshot history for a URL."""
    deck = WatchDeck()
    snapshots = asyncio.run(deck.history(url, count=count))

    if not snapshots:
        console.print("[dim]No history. Run `watchdeck check` first.[/dim]")
    else:
        table = Table(title=f"History: {url}")
        table.add_column("ID", justify="right")
        table.add_column("Timestamp")
        table.add_column("Words", justify="right")
        table.add_column("Hash", style="dim", max_width=16)

        for s in snapshots:
            table.add_row(
                str(s["id"]),
                s["timestamp"] or "",
                str(s.get("word_count", "")),
                (s.get("content_hash") or "")[:16],
            )
        console.print(table)

    asyncio.run(deck.close())


@main.command("diff")
@click.argument("url")
@click.option("--before", type=int, help="Before snapshot ID")
@click.option("--after", type=int, help="After snapshot ID")
def diff_cmd(url, before, after):
    """Show diff between snapshots."""
    deck = WatchDeck()
    try:
        result = asyncio.run(deck.diff(url, before_id=before, after_id=after))
        if result["changed"]:
            console.print(f"[green]{result['summary']}[/green]\n")
            if result["changed_sections"]:
                console.print(f"Changed sections: {', '.join(result['changed_sections'])}\n")
            console.print(result["unified_diff"])
        else:
            console.print("[dim]No changes between snapshots.[/dim]")
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")

    asyncio.run(deck.close())


if __name__ == "__main__":
    main()
