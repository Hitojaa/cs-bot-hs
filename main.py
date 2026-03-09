"""
CS2 Opponent Glock-18 Headshot % Bot
=====================================
Reads CS2 Game State Integration (GSI) events and displays
the Glock-18 headshot percentage of each opponent in real time.

Usage:
    python main.py

Prerequisites:
    1. Install dependencies:  pip install -r requirements.txt
    2. Copy the GSI config:   see README.md
    3. Launch CS2, join a game — stats appear automatically.
"""

import sys
import time
import threading
from rich.console import Console
from rich.table import Table
from rich.live import Live
from rich import box

import gsi_listener
import stats_scraper

console = Console()

GSI_PORT = 3000

# ──────────────────────────────────────────────────────────────────────────────
# State
# ──────────────────────────────────────────────────────────────────────────────

# steamid -> stats dict (populated asynchronously)
_stats_results: dict[str, dict] = {}
_stats_lock = threading.Lock()

# Set of steamids currently being fetched (to avoid duplicate requests)
_fetching: set[str] = set()
_fetching_lock = threading.Lock()

_last_known_opponents: list[str] = []
_last_map_phase: str | None = None


# ──────────────────────────────────────────────────────────────────────────────
# Async stat fetching
# ──────────────────────────────────────────────────────────────────────────────

def _fetch_stats_async(steamid: str, name: str):
    """Fetch stats for one player in a background thread."""
    with _fetching_lock:
        if steamid in _fetching:
            return
        _fetching.add(steamid)

    result = stats_scraper.fetch_glock_stats(steamid)
    result["name"] = name  # store display name alongside stats

    with _stats_lock:
        _stats_results[steamid] = result

    with _fetching_lock:
        _fetching.discard(steamid)


def trigger_fetch_for_opponents(opponents: list[tuple[str, str]]):
    """
    Launch background fetch threads for each opponent not already fetched.
    opponents: list of (steamid, name)
    """
    for steamid, name in opponents:
        with _stats_lock:
            already_have = steamid in _stats_results
        if already_have:
            continue
        t = threading.Thread(
            target=_fetch_stats_async,
            args=(steamid, name),
            daemon=True,
        )
        t.start()


# ──────────────────────────────────────────────────────────────────────────────
# Display
# ──────────────────────────────────────────────────────────────────────────────

def _hs_color(pct: float) -> str:
    """Return a Rich color tag based on HS percentage."""
    if pct >= 60:
        return "red"
    if pct >= 40:
        return "yellow"
    return "green"


def build_table(
    opponents: list[tuple[str, str]],
    map_phase: str | None,
) -> Table:
    """Build a Rich table showing Glock-18 stats for each opponent."""
    phase_str = map_phase or "waiting..."
    title = f"[bold cyan]CS2 Glock-18 HS% Tracker[/bold cyan]  |  Phase: [bold]{phase_str}[/bold]"

    table = Table(
        title=title,
        box=box.ROUNDED,
        show_lines=True,
        min_width=70,
    )
    table.add_column("Player", style="bold white", min_width=20)
    table.add_column("SteamID64", style="dim", min_width=18)
    table.add_column("Glock Kills", justify="right", min_width=12)
    table.add_column("Headshots", justify="right", min_width=10)
    table.add_column("HS %", justify="right", min_width=8)
    table.add_column("Status", min_width=12)

    if not opponents:
        table.add_row(
            "[dim]No opponents detected yet[/dim]",
            "", "", "", "", "",
        )
        return table

    with _stats_lock:
        results_snapshot = dict(_stats_results)

    with _fetching_lock:
        fetching_snapshot = set(_fetching)

    for steamid, name in opponents:
        if steamid in results_snapshot:
            r = results_snapshot[steamid]
            if r.get("error"):
                table.add_row(
                    name,
                    steamid,
                    "-",
                    "-",
                    "-",
                    f"[dim]{r['error'][:30]}[/dim]",
                )
            else:
                pct = r["hs_percent"]
                color = _hs_color(pct)
                table.add_row(
                    name,
                    steamid,
                    str(r["kills"]),
                    str(r["headshots"]),
                    f"[{color}]{pct:.1f}%[/{color}]",
                    "[green]OK[/green]",
                )
        elif steamid in fetching_snapshot:
            table.add_row(
                name, steamid, "…", "…", "…", "[yellow]fetching…[/yellow]"
            )
        else:
            table.add_row(
                name, steamid, "-", "-", "-", "[dim]pending[/dim]"
            )

    return table


# ──────────────────────────────────────────────────────────────────────────────
# Main loop
# ──────────────────────────────────────────────────────────────────────────────

def get_opponents(state: dict) -> list[tuple[str, str]]:
    """
    Return a list of (steamid, name) for the players on the OPPOSING team.
    Falls back to all players (excluding self) if team data is unavailable.
    """
    local_steamid = state.get("local_steamid")
    local_team = state.get("local_team")
    all_players = state.get("all_players", {})

    opponents = []
    for steamid, info in all_players.items():
        if steamid == local_steamid:
            continue
        # If we know our team, filter to the other team only
        if local_team and info.get("team"):
            if info["team"] == local_team:
                continue
        opponents.append((steamid, info.get("name", steamid)))

    return opponents


def main():
    console.print(
        "\n[bold cyan]CS2 Glock-18 HS% Bot[/bold cyan] — "
        f"Starting GSI listener on port [bold]{GSI_PORT}[/bold]…\n"
    )

    gsi_listener.start_gsi_server(port=GSI_PORT)
    console.print(
        f"[green]GSI server running[/green] on http://127.0.0.1:{GSI_PORT}\n"
        "Waiting for CS2 to connect… (launch CS2 and join a game)\n"
    )

    with Live(
        build_table([], None),
        console=console,
        refresh_per_second=2,
        transient=False,
    ) as live:
        while True:
            # Wait up to 1 s for a new GSI payload
            gsi_listener.wait_for_update(timeout=1.0)

            state = gsi_listener.get_state()
            opponents = get_opponents(state)
            map_phase = state.get("map_phase")

            # Trigger async stats fetches for new opponents
            if opponents:
                trigger_fetch_for_opponents(opponents)

            # Update the live display
            live.update(build_table(opponents, map_phase))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        console.print("\n[bold red]Stopped.[/bold red]")
        sys.exit(0)
