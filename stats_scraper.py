"""
Stats scraper for csstats.gg.
Fetches Glock-18 headshot % for a given SteamID64.

csstats.gg URL pattern:
  https://csstats.gg/player/<steamid64>

The per-weapon stats are loaded via an AJAX call:
  https://csstats.gg/player/<steamid64>/weapons

We parse the JSON response to find the Glock-18 entry and compute:
  hs_percent = (headshots / kills) * 100
"""

import time
import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://csstats.gg/",
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)

# Simple in-process cache: steamid -> result dict
_cache: dict[str, dict] = {}
_CACHE_TTL = 300  # seconds
_cache_time: dict[str, float] = {}

GLOCK_NAMES = {"Glock-18", "Glock18", "glock18", "Glock 18"}


def _is_cache_fresh(steamid: str) -> bool:
    return (
        steamid in _cache
        and (time.time() - _cache_time.get(steamid, 0)) < _CACHE_TTL
    )


def fetch_glock_stats(steamid: str, timeout: int = 10) -> dict:
    """
    Returns a dict:
    {
        "steamid": str,
        "kills": int,
        "headshots": int,
        "hs_percent": float,   # 0.0–100.0
        "error": str | None,
    }
    """
    if _is_cache_fresh(steamid):
        return _cache[steamid]

    result = {
        "steamid": steamid,
        "kills": 0,
        "headshots": 0,
        "hs_percent": 0.0,
        "error": None,
    }

    try:
        # First hit the player page to get a session cookie (anti-bot measure)
        player_url = f"https://csstats.gg/player/{steamid}"
        resp = SESSION.get(player_url, timeout=timeout)
        if resp.status_code == 404:
            result["error"] = "Profile not found (private or never played)"
            return result
        if resp.status_code != 200:
            result["error"] = f"HTTP {resp.status_code} on player page"
            return result

        # Now fetch the weapons JSON endpoint
        weapons_url = f"https://csstats.gg/player/{steamid}/weapons"
        resp_w = SESSION.get(weapons_url, timeout=timeout)
        if resp_w.status_code != 200:
            # Fallback: try to parse weapons from the HTML page directly
            result = _parse_weapons_from_html(resp.text, result)
        else:
            try:
                data = resp_w.json()
                result = _parse_weapons_json(data, result)
            except ValueError:
                # Response wasn't JSON — parse the HTML fallback
                result = _parse_weapons_from_html(resp.text, result)

    except requests.RequestException as exc:
        result["error"] = f"Network error: {exc}"

    _cache[steamid] = result
    _cache_time[steamid] = time.time()
    return result


def _parse_weapons_json(data: dict | list, result: dict) -> dict:
    """
    Parse the JSON returned by /player/<id>/weapons.
    The structure can vary; we look for an entry whose 'weapon_name' matches Glock-18.
    Typical structure:
      { "weapons": [ { "weapon_name": "Glock-18", "kills": 120, "headshots": 60, ... }, ... ] }
    or a list directly.
    """
    weapons = data if isinstance(data, list) else data.get("weapons", [])

    for weapon in weapons:
        name = weapon.get("weapon_name", "") or weapon.get("name", "")
        if name in GLOCK_NAMES or "glock" in name.lower():
            kills = int(weapon.get("kills", 0) or 0)
            headshots = int(weapon.get("headshots", 0) or 0)
            hs_pct = (headshots / kills * 100) if kills > 0 else 0.0
            result["kills"] = kills
            result["headshots"] = headshots
            result["hs_percent"] = round(hs_pct, 1)
            return result

    result["error"] = "Glock-18 not found in weapon stats (no kills recorded?)"
    return result


def _parse_weapons_from_html(html: str, result: dict) -> dict:
    """
    HTML fallback: parse the weapons table directly from the player page.
    csstats.gg renders a weapons section with rows per weapon.
    """
    soup = BeautifulSoup(html, "lxml")

    # Look for weapon rows that mention glock
    for row in soup.find_all("tr"):
        cells = row.find_all("td")
        if not cells:
            continue
        row_text = row.get_text(" ", strip=True).lower()
        if "glock" not in row_text:
            continue

        # Try to extract kills and headshots from cells
        # Typical column order: Weapon | Kills | Headshots | HS% | Deaths | ...
        try:
            # Find numeric values
            numbers = []
            for cell in cells:
                text = cell.get_text(strip=True).replace(",", "")
                if text.isdigit():
                    numbers.append(int(text))
                elif text.endswith("%"):
                    pass  # skip percentages, compute ourselves

            if len(numbers) >= 2:
                kills = numbers[0]
                headshots = numbers[1]
                hs_pct = (headshots / kills * 100) if kills > 0 else 0.0
                result["kills"] = kills
                result["headshots"] = headshots
                result["hs_percent"] = round(hs_pct, 1)
                return result
        except (ValueError, IndexError):
            continue

    result["error"] = "Could not parse Glock-18 stats from page (profile may be private)"
    return result


def fetch_stats_bulk(steamids: list[str], delay: float = 0.5) -> dict[str, dict]:
    """
    Fetch stats for multiple SteamIDs, with a small delay between requests
    to avoid rate-limiting.
    Returns a dict: steamid -> stats dict.
    """
    results = {}
    for i, steamid in enumerate(steamids):
        if i > 0:
            time.sleep(delay)
        results[steamid] = fetch_glock_stats(steamid)
    return results
