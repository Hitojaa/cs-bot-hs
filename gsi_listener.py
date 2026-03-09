"""
CS2 Game State Integration (GSI) listener.
Receives JSON payloads from CS2 and extracts opponent SteamIDs.
"""

import threading
from flask import Flask, request, jsonify

app = Flask(__name__)

# Shared state — updated by Flask, read by main bot
_state_lock = threading.Lock()
_current_state = {
    "local_steamid": None,
    "local_team": None,      # "CT" or "T"
    "all_players": {},       # steamid -> {"name": ..., "team": ...}
    "map_phase": None,       # "warmup", "live", "gameover", etc.
}
_new_data_event = threading.Event()


def get_state():
    with _state_lock:
        return dict(_current_state)


def _update_state(payload: dict):
    with _state_lock:
        # Map phase
        if "map" in payload:
            _current_state["map_phase"] = payload["map"].get("phase")

        # Local player's steamid and team
        if "provider" in payload:
            _current_state["local_steamid"] = payload["provider"].get("steamid")

        if "player" in payload and "team" in payload["player"]:
            _current_state["local_team"] = payload["player"]["team"]

        # All players (only available in "allplayers" key, requires observer_slot or server)
        if "allplayers" in payload:
            players = {}
            for steamid, info in payload["allplayers"].items():
                players[steamid] = {
                    "name": info.get("name", "Unknown"),
                    "team": info.get("team", ""),
                }
            _current_state["all_players"] = players


@app.route("/", methods=["POST"])
def gsi_endpoint():
    payload = request.get_json(silent=True)
    if payload:
        _update_state(payload)
        _new_data_event.set()
    return jsonify({"status": "ok"}), 200


def start_gsi_server(host: str = "127.0.0.1", port: int = 3000):
    """Start the GSI HTTP server in a daemon thread."""
    thread = threading.Thread(
        target=lambda: app.run(host=host, port=port, debug=False, use_reloader=False),
        daemon=True,
    )
    thread.start()
    return thread


def wait_for_update(timeout: float = 1.0) -> bool:
    """Block until a new GSI payload arrives. Returns True if data received."""
    triggered = _new_data_event.wait(timeout=timeout)
    if triggered:
        _new_data_event.clear()
    return triggered
