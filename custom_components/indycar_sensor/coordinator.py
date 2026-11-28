"""DataUpdateCoordinator for IndyCar Sensor (IndyCar Race Control + ESPN + Demo Mode)."""
from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone
import logging
import time
from typing import Any

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (
    CAR_COLORS,
    CONF_LIVE_DELAY,
    CONF_POLL_INTERVAL,
    CONF_SERIES,
    DEFAULT_LIVE_DELAY,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    ENGINE_MAP,
    ESPN_SCOREBOARD_URL,
    ESPN_STANDINGS_URL,
    FLAG_NORMALIZE,
    SERIES_META,
    TYRE_MAP,
)

_LOGGER = logging.getLogger(__name__)
_IDLE_INTERVAL = timedelta(minutes=10)
_STATIC_CACHE_SECONDS = 3600


def _norm_engine(raw: str | None) -> tuple[str, str]:
    key = str(raw or "").strip().lower()
    return ENGINE_MAP.get(key, (key.upper() or "INDY", "#8A8F9C"))


def _norm_tyre(raw: str | None) -> tuple[str, str]:
    key = str(raw or "").strip().lower()
    return TYRE_MAP.get(key, ("PRIMARY", "#D4D8E2"))


def _car_colors(num: str | None, fallback: str) -> tuple[str, str]:
    n = str(num or "").strip()
    if n in CAR_COLORS:
        return CAR_COLORS[n]
    return (fallback, "#FFFFFF")


def _hex_to_rgb(hex_color: str | None) -> list[int]:
    h = str(hex_color or "#FFFFFF").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)]
    except (ValueError, IndexError):
        return [255, 255, 255]


def _tla(full_name: str | None, num: str | None) -> str:
    name = str(full_name or "").strip()
    if not name:
        return f"#{num}" if num else "---"
    parts = [p for p in name.replace(".", "").split() if p.lower() not in ("jr", "sr", "ii", "iii")]
    last = parts[-1] if parts else name
    clean = "".join(ch for ch in last if ch.isalpha())
    return (clean or last)[:3].upper()


def _parse_iso(val: str | None) -> datetime | None:
    if not val:
        return None
    s = str(val).strip()
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _norm_flag(raw: Any) -> str:
    if raw is None:
        return "INACTIVE"
    key = str(raw).strip().lower()
    return FLAG_NORMALIZE.get(key, "INACTIVE")


def _detect_track_type(name: str | None) -> str:
    n = str(name or "").lower()
    if any(k in n for k in ("indianapolis motor speedway", "indy 500", "gateway", "iowa", "milwaukee", "nashville superspeedway", "texas", "phoenix", "oval", "speedway")):
        if "road course" in n or "grand prix of indianapolis" in n:
            return "ROAD"
        return "OVAL"
    if any(k in n for k in ("st. petersburg", "long beach", "detroit", "toronto", "arlington", "street")):
        return "STREET"
    return "ROAD"


def _build_demo_snapshot(series_key: str, demo_flag: str, tick: int) -> dict[str, Any]:
    """Generate a rich realistic live IndyCar / INDY NXT snapshot for offseason testing."""
    meta = SERIES_META[series_key]
    cycle = ["Green", "Caution", "White", "Checkered"]
    chosen = cycle[(tick // 2) % len(cycle)] if demo_flag == "Auto Cycle" else demo_flag
    is_nxt = series_key == "indynxt"
    total_laps = 35 if is_nxt else 200
    demo_lap = 24 if is_nxt else 156

    flag_lookup = {
        "Green": ("GREEN", demo_lap, "GREEN FLAG · 228 MPH INTO TURN 1 AT INDIANAPOLIS"),
        "Caution": ("YELLOW", demo_lap + 2, "FULL-COURSE YELLOW · DEBRIS IN TURN 2 · PACE CAR DEPLOYED"),
        "Red": ("RED", demo_lap + 3, "RED FLAG · CARS STOPPED ON PIT LANE FOR BARRIER REPAIR"),
        "White": ("WHITE", total_laps, "WHITE FLAG! ONE LAP TO GO FOR THE BORG-WARNER TROPHY!"),
        "Checkered": ("CHECKERED", total_laps, "CHECKERED FLAG! VICTORY OVER THE YARD OF BRICKS!"),
    }
    flag_str, lap, note = flag_lookup.get(chosen, flag_lookup["Green"])
    sess_status = "finished" if flag_str == "CHECKERED" else "live"

    if is_nxt:
        rows = [
            ("28", "Dennis Hauger", "Andretti Global", "HONDA", "#007AC2", "#FFFFFF", "ALTERNATE", "#22C55E", 95, True, "188.4", "LEAD"),
            ("16", "Caio Collet", "HMD Motorsports", "HONDA", "#E10600", "#FFD400", "PRIMARY", "#D4D8E2", 112, False, "188.1", "-0.34s"),
            ("99", "Myles Rowe", "Abel Motorsports", "HONDA", "#22C55E", "#14161C", "ALTERNATE", "#22C55E", 88, False, "187.9", "-0.71s"),
        ]
        race_name = "Freedom 100 (Demo)"
        track_type = "OVAL"
    else:
        rows = [
            ("10", "Alex Palou", "Chip Ganassi Racing", "HONDA", "#FFD400", "#E10600", "ALTERNATE", "#22C55E", 118, flag_str == "GREEN", "228.4", "LEAD"),
            ("5", "Pato O'Ward", "Arrow McLaren", "CHEVY", "#FF6A00", "#14161C", "PRIMARY", "#D4D8E2", 142, False, "228.1", "-0.21s"),
            ("2", "Josef Newgarden", "Team Penske", "CHEVY", "#E10600", "#FFFFFF", "ALTERNATE", "#22C55E", 94, False, "227.8", "-0.49s"),
        ]
        race_name = "Indianapolis 500 (Demo)"
        track_type = "OVAL"

    top_three = [
        {
            "position": idx + 1,
            "car_number": num,
            "full_name": name,
            "tla": _tla(name, num),
            "team": team,
            "engine": eng,
            "color": col,
            "color_rgb": _hex_to_rgb(col),
            "accent": acc,
            "tyre": tyre,
            "tyre_color": tyre_col,
            "p2p_remaining": p2p,
            "p2p_active": p2p_act,
            "last_lap_speed": spd,
            "delta": delta,
            "pit_stops": 4 if not is_nxt else 1,
        }
        for idx, (num, name, team, eng, col, acc, tyre, tyre_col, p2p, p2p_act, spd, delta) in enumerate(rows)
    ]

    now = datetime.now(timezone.utc)
    race_start = (now - timedelta(hours=1, minutes=20)).isoformat()
    schedule = [
        {"name": "Practice", "short": "Practice", "start_utc": (now - timedelta(days=2)).isoformat(), "state": "done"},
        {"name": "Qualifying", "short": "Quali", "start_utc": (now - timedelta(days=1)).isoformat(), "state": "done"},
        {"name": "Warmup", "short": "Warmup", "start_utc": (now - timedelta(hours=4)).isoformat(), "state": "done"},
        {"name": "Race", "short": "Race", "start_utc": race_start, "state": "done" if sess_status == "finished" else "live"},
    ]

    standings = (
        [
            {"position": 1, "car_number": "28", "full_name": "Dennis Hauger", "tla": "HAU", "engine": "HONDA", "color": "#007AC2", "points": 318, "wins": 4, "delta": 0},
            {"position": 2, "car_number": "16", "full_name": "Caio Collet", "tla": "COL", "engine": "HONDA", "color": "#E10600", "points": 284, "wins": 2, "delta": -34},
            {"position": 3, "car_number": "99", "full_name": "Myles Rowe", "tla": "ROW", "engine": "HONDA", "color": "#22C55E", "points": 261, "wins": 1, "delta": -57},
            {"position": 4, "car_number": "26", "full_name": "Lochie Hughes", "tla": "HUG", "engine": "HONDA", "color": "#FFD400", "points": 244, "wins": 1, "delta": -74},
            {"position": 5, "car_number": "10", "full_name": "Salvador de Alba", "tla": "DEA", "engine": "HONDA", "color": "#8B5CF6", "points": 229, "wins": 0, "delta": -89},
        ]
        if is_nxt
        else [
            {"position": 1, "car_number": "10", "full_name": "Alex Palou", "tla": "PAL", "engine": "HONDA", "color": "#FFD400", "points": 544, "wins": 4, "delta": 0},
            {"position": 2, "car_number": "5", "full_name": "Pato O'Ward", "tla": "OWA", "engine": "CHEVY", "color": "#FF6A00", "points": 502, "wins": 3, "delta": -42},
            {"position": 3, "car_number": "3", "full_name": "Scott McLaughlin", "tla": "MCL", "engine": "CHEVY", "color": "#FFD400", "points": 488, "wins": 2, "delta": -56},
            {"position": 4, "car_number": "26", "full_name": "Colton Herta", "tla": "HER", "engine": "HONDA", "color": "#007AC2", "points": 465, "wins": 2, "delta": -79},
            {"position": 5, "car_number": "2", "full_name": "Josef Newgarden", "tla": "NEW", "engine": "CHEVY", "color": "#E10600", "points": 441, "wins": 2, "delta": -103},
        ]
    )

    engine_standings = [
        {"position": 1, "engine": "Chevrolet", "short": "CHV", "color": "#FFD400", "points": 1412, "wins": 9},
        {"position": 2, "engine": "Honda", "short": "HON", "color": "#E10600", "points": 1368, "wins": 8},
    ]

    return {
        "demo_mode": True,
        "series": series_key,
        "series_label": meta["label"],
        "flag_status": flag_str,
        "session_status": sess_status,
        "run_name": race_name,
        "run_type": "Race",
        "race_name": race_name,
        "track_name": "Indianapolis Motor Speedway",
        "track_type": track_type,
        "track_length": 2.5,
        "lap_number": lap,
        "laps_in_race": total_laps,
        "laps_to_go": max(0, total_laps - lap),
        "cautions": 4 if flag_str != "YELLOW" else 5,
        "lead_changes": 28 if not is_nxt else 9,
        "race_control": note,
        "top_three": top_three,
        "next_race": {
            "round": 6 if not is_nxt else 4,
            "total_races": 17 if not is_nxt else 14,
            "race_name": race_name,
            "track_name": "Indianapolis Motor Speedway",
            "track_location": "Speedway, IN",
            "track_type": track_type,
            "track_length": 2.5,
            "scheduled_laps": total_laps,
            "scheduled_distance": 500 if not is_nxt else 100,
            "race_date_utc": race_start,
            "tv_broadcaster": "FOX",
            "schedule": schedule,
        },
        "last_race": {
            "round": 5 if not is_nxt else 3,
            "race_name": "Sonsio Grand Prix",
            "race_date_utc": (now - timedelta(days=14)).isoformat(),
            "winner": top_three[0]["full_name"],
            "results": top_three,
        },
        "driver_standings": standings,
        "engine_standings": engine_standings,
        "season_races": [
            {"round": i + 1, "race_name": f"Round {i + 1}", "track_type": "OVAL" if i in (5, 10, 11, 15, 16) else ("STREET" if i in (0, 2, 6, 12) else "ROAD"), "completed": i < 5}
            for i in range(17 if not is_nxt else 14)
        ],
    }


class IndyCarDataCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator polling IndyCar Race Control & ESPN public feeds with TV delay & Demo Mode."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.series_key: str = entry.data[CONF_SERIES]
        self.meta: dict[str, Any] = SERIES_META[self.series_key]

        self.live_delay: int = int(
            entry.options.get(CONF_LIVE_DELAY, entry.data.get(CONF_LIVE_DELAY, DEFAULT_LIVE_DELAY))
        )
        self.poll_interval: int = int(
            entry.options.get(CONF_POLL_INTERVAL, entry.data.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL))
        )
        self.demo_mode: bool = False
        self.demo_flag: str = "Auto Cycle"
        self.no_spoiler_mode: bool = False

        self._demo_tick: int = 0
        self._buffer: deque[tuple[float, dict[str, Any]]] = deque(maxlen=120)
        self._static_ts: float = 0.0
        self._espn_events: list[dict[str, Any]] = []
        self._espn_standings: list[dict[str, Any]] = []
        self._drivers_meta: dict[str, dict[str, Any]] = {}

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.series_key}",
            update_interval=timedelta(seconds=self.poll_interval),
        )

    async def _fetch_json(self, url: str) -> Any:
        session = async_get_clientsession(self.hass)
        try:
            async with session.get(url, timeout=12) as resp:
                if resp.status != 200:
                    return None
                return await resp.json(content_type=None)
        except (ClientError, TimeoutError, ValueError) as err:
            _LOGGER.debug("IndyCar fetch error for %s: %s", url, err)
            return None

    async def _refresh_static_feeds(self, now_dt: datetime) -> None:
        if time.monotonic() - self._static_ts < _STATIC_CACHE_SECONDS and self._espn_events:
            return

        # Fetch official Race Control drivers roster
        drv_raw = await self._fetch_json(self.meta["drivers_feed"])
        if isinstance(drv_raw, dict):
            entries = drv_raw.get("drivers") or drv_raw.get("Entries") or []
            for d in entries if isinstance(entries, list) else []:
                num = str(d.get("Number") or d.get("CarNumber") or d.get("number") or "").strip()
                if num:
                    self._drivers_meta[num] = d

        # Fetch ESPN public IndyCar schedule & standings (for NTT INDYCAR SERIES)
        if self.series_key == "indycar":
            sb = await self._fetch_json(ESPN_SCOREBOARD_URL.format(year=now_dt.year))
            events = (sb or {}).get("events") if isinstance(sb, dict) else None
            if not events:
                sb_prev = await self._fetch_json(ESPN_SCOREBOARD_URL.format(year=now_dt.year - 1))
                events = (sb_prev or {}).get("events") if isinstance(sb_prev, dict) else []
            if isinstance(events, list):
                self._espn_events = events

            st = await self._fetch_json(ESPN_STANDINGS_URL)
            if isinstance(st, dict):
                children = st.get("children") or []
                rows = []
                for ch in children:
                    entries = ((ch.get("standings") or {}).get("entries")) or []
                    if entries:
                        rows = entries
                        break
                if rows:
                    self._espn_standings = rows

        self._static_ts = time.monotonic()

    def _apply_delay_buffer(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        now_ts = time.monotonic()
        self._buffer.append((now_ts, snapshot))
        if self.live_delay <= 0:
            return snapshot
        target_ts = now_ts - self.live_delay
        chosen = self._buffer[0][1]
        for ts, snap in self._buffer:
            if ts <= target_ts:
                chosen = snap
            else:
                break
        return chosen

    def _parse_live(self, raw: dict[str, Any], now_dt: datetime) -> dict[str, Any]:
        # Handle IndyCar Race Control timingscoring-ris.json / timingscoring.json shapes
        ts_obj = raw.get("timing_results") or raw.get("TimingResults") or raw if isinstance(raw, dict) else {}
        hb = ts_obj.get("heartbeat") or ts_obj.get("Heartbeat") or ts_obj if isinstance(ts_obj, dict) else {}

        # Filter series match when series tag is present in feed
        feed_series = str(hb.get("Series") or hb.get("series") or hb.get("EventName") or "").lower()
        series_mismatch = False
        if feed_series:
            is_feed_nxt = "nxt" in feed_series or "lights" in feed_series
            if self.series_key == "indynxt" and not is_feed_nxt:
                series_mismatch = True
            elif self.series_key == "indycar" and is_feed_nxt:
                series_mismatch = True

        raw_flag = None if series_mismatch else (hb.get("FlagStatus") or hb.get("flagStatus") or hb.get("flag_status"))
        flag_str = _norm_flag(raw_flag)
        lap = 0 if series_mismatch else int(hb.get("LapNumber") or hb.get("lapNumber") or hb.get("CurrentLap") or 0)
        total_laps = 0 if series_mismatch else int(hb.get("TotalLaps") or hb.get("totalLaps") or hb.get("ScheduledLaps") or 0)
        laps_to_go = max(0, total_laps - lap) if total_laps else 0

        # Auto-detect White Flag (Final Lap under green!)
        if flag_str == "GREEN" and total_laps > 0 and laps_to_go == 1:
            flag_str = "WHITE"

        if flag_str in ("GREEN", "YELLOW", "RED", "WHITE"):
            sess_status = "live"
        elif flag_str == "WARMUP":
            sess_status = "pre"
        elif flag_str == "CHECKERED":
            sess_status = "finished"
        else:
            sess_status = "idle"

        top_three: list[dict[str, Any]] = []
        items = [] if series_mismatch else (ts_obj.get("Item") or ts_obj.get("entries") or ts_obj.get("Entries") or [])
        if isinstance(items, list) and items:
            sorted_items = sorted(items, key=lambda x: int(x.get("OverallRank") or x.get("Position") or x.get("pos") or 999))
            for item in sorted_items[:3]:
                num = str(item.get("No") or item.get("CarNumber") or item.get("number") or "").strip()
                meta_d = self._drivers_meta.get(num, {})
                first = item.get("FirstName") or meta_d.get("FirstName") or ""
                last = item.get("LastName") or meta_d.get("LastName") or ""
                full_name = f"{first} {last}".strip() or item.get("DriverName") or f"Car #{num}"
                eng_raw = item.get("Engine") or meta_d.get("Engine") or ("Honda" if self.series_key == "indynxt" else "")
                eng, eng_col = _norm_engine(eng_raw)
                col, acc = _car_colors(num, eng_col)
                tyre, tyre_col = _norm_tyre(item.get("Tire") or item.get("TireType") or item.get("tire"))
                p2p_rem = int(float(item.get("OverTakeRemaining") or item.get("P2PRemaining") or 0))
                p2p_act = bool(item.get("OverTakeActive") or item.get("P2PActive") or False)
                pos = int(item.get("OverallRank") or item.get("Position") or len(top_three) + 1)
                gap_raw = item.get("Gap") or item.get("BehindLeader") or ""
                delta = "LEAD" if pos == 1 else (str(gap_raw) if gap_raw else "")
                spd_raw = item.get("LastSpeed") or item.get("LastLapSpeed") or ""
                top_three.append(
                    {
                        "position": pos,
                        "car_number": num,
                        "full_name": full_name,
                        "tla": _tla(full_name, num),
                        "team": item.get("Team") or meta_d.get("Team") or "",
                        "engine": eng,
                        "color": col,
                        "color_rgb": _hex_to_rgb(col),
                        "accent": acc,
                        "tyre": tyre,
                        "tyre_color": tyre_col,
                        "p2p_remaining": p2p_rem,
                        "p2p_active": p2p_act,
                        "last_lap_speed": f"{float(spd_raw):.1f}" if spd_raw else "",
                        "delta": delta,
                        "pit_stops": int(item.get("PitStops") or 0),
                    }
                )

        # Parse ESPN events for schedule, next race, last race
        next_ev: dict[str, Any] = {}
        last_ev: dict[str, Any] = {}
        season_races: list[dict[str, Any]] = []
        for idx, ev in enumerate(self._espn_events):
            ev_dt = _parse_iso(ev.get("date"))
            ev_name = ev.get("name") or ev.get("shortName") or f"Round {idx + 1}"
            comp = (ev.get("competitions") or [{}])[0]
            venue = (comp.get("venue") or {}).get("fullName") or ""
            completed = bool(((ev.get("status") or {}).get("type") or {}).get("completed"))
            season_races.append(
                {
                    "round": idx + 1,
                    "race_name": ev_name,
                    "track_name": venue,
                    "track_type": _detect_track_type(f"{ev_name} {venue}"),
                    "completed": completed,
                }
            )
            if completed:
                last_ev = {"round": idx + 1, "event": ev}
            elif not next_ev and (not ev_dt or ev_dt > now_dt - timedelta(hours=6)):
                next_ev = {"round": idx + 1, "event": ev}

        if not next_ev and self._espn_events:
            next_ev = {"round": len(self._espn_events), "event": self._espn_events[-1]}

        next_race_obj: dict[str, Any] = {"round": 0, "total_races": len(season_races), "race_name": self.meta["label"], "track_name": "", "track_location": "", "track_type": "ROAD", "track_length": 0, "scheduled_laps": 0, "scheduled_distance": 0, "race_date_utc": "", "tv_broadcaster": "", "schedule": []}
        if next_ev.get("event"):
            ev = next_ev["event"]
            comp = (ev.get("competitions") or [{}])[0]
            venue = comp.get("venue") or {}
            addr = venue.get("address") or {}
            loc = ", ".join(p for p in [addr.get("city"), addr.get("state")] if p)
            bcasts = comp.get("broadcasts") or []
            tv = (bcasts[0].get("names") or [""])[0] if bcasts else ""
            ev_dt = _parse_iso(ev.get("date"))
            ev_name = ev.get("name") or self.meta["label"]
            v_name = venue.get("fullName") or ""
            next_race_obj = {
                "round": next_ev["round"],
                "total_races": len(season_races),
                "race_name": ev_name,
                "track_name": v_name,
                "track_location": loc,
                "track_type": _detect_track_type(f"{ev_name} {v_name}"),
                "track_length": 0,
                "scheduled_laps": total_laps,
                "scheduled_distance": 0,
                "race_date_utc": ev.get("date") or "",
                "tv_broadcaster": tv,
                "schedule": (
                    [{"name": "Race", "short": "Race", "start_utc": ev_dt.isoformat(), "state": "live" if sess_status == "live" else "up"}]
                    if ev_dt
                    else []
                ),
            }

        last_results: list[dict[str, Any]] = []
        last_race_name = ""
        last_race_date = ""
        last_round = last_ev.get("round", 0)
        if last_ev.get("event"):
            ev = last_ev["event"]
            last_race_name = ev.get("name") or ""
            last_race_date = ev.get("date") or ""
            comp = (ev.get("competitions") or [{}])[0]
            for c_idx, c_row in enumerate((comp.get("competitors") or [])[:5]):
                ath = c_row.get("athlete") or {}
                nm = ath.get("displayName") or "Driver"
                num = str(c_row.get("order") or c_idx + 1)
                col, acc = _car_colors(num, "#007AC2")
                last_results.append(
                    {
                        "position": c_idx + 1,
                        "car_number": num,
                        "full_name": nm,
                        "tla": _tla(nm, num),
                        "color": col,
                        "accent": acc,
                        "delta": "Winner" if c_idx == 0 else "",
                    }
                )

        # Parse ESPN standings
        standings: list[dict[str, Any]] = []
        lead_pts = 0
        for idx, row in enumerate(self._espn_standings[:15]):
            ath = row.get("athlete") or {}
            nm = ath.get("displayName") or "Driver"
            stats = {s.get("name"): s.get("value") for s in (row.get("stats") or [])}
            pts = int(stats.get("points") or stats.get("championshipPts") or 0)
            wins = int(stats.get("wins") or 0)
            if idx == 0:
                lead_pts = pts
            num = str(ath.get("jersey") or idx + 1)
            col, _ = _car_colors(num, "#007AC2")
            standings.append(
                {
                    "position": idx + 1,
                    "car_number": num,
                    "full_name": nm,
                    "tla": _tla(nm, num),
                    "engine": "",
                    "color": col,
                    "points": pts,
                    "wins": wins,
                    "delta": pts - lead_pts if idx > 0 else 0,
                }
            )

        race_name = (None if series_mismatch else (hb.get("EventName") or hb.get("SessionName"))) or next_race_obj["race_name"]
        track_name = (None if series_mismatch else hb.get("TrackName")) or next_race_obj["track_name"]
        track_type = _detect_track_type(f"{race_name} {track_name}")
        run_type = str(hb.get("SessionType") or ("Race" if sess_status == "live" else "")) if not series_mismatch else ""

        return {
            "demo_mode": False,
            "series": self.series_key,
            "series_label": self.meta["label"],
            "flag_status": flag_str,
            "session_status": sess_status,
            "run_name": race_name,
            "run_type": run_type or "Race",
            "race_name": race_name,
            "track_name": track_name,
            "track_type": track_type,
            "track_length": next_race_obj.get("track_length") or 0,
            "lap_number": lap,
            "laps_in_race": total_laps,
            "laps_to_go": laps_to_go,
            "cautions": 0 if series_mismatch else int(hb.get("NumberOfCautions") or hb.get("Cautions") or 0),
            "lead_changes": 0 if series_mismatch else int(hb.get("LeadChanges") or 0),
            "race_control": f"{flag_str} FLAG · LAP {lap}/{total_laps}" if sess_status == "live" else "",
            "top_three": top_three,
            "next_race": next_race_obj,
            "last_race": {
                "round": last_round,
                "race_name": last_race_name,
                "race_date_utc": last_race_date,
                "winner": last_results[0]["full_name"] if last_results else "",
                "results": last_results,
            },
            "driver_standings": standings,
            "engine_standings": [],
            "season_races": season_races,
        }

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch latest live telemetry or return Demo Mode snapshot."""
        if self.demo_mode:
            self._demo_tick += 1
            self.update_interval = timedelta(seconds=max(5, self.poll_interval))
            return _build_demo_snapshot(self.series_key, self.demo_flag, self._demo_tick)

        now_dt = datetime.now(timezone.utc)
        await self._refresh_static_feeds(now_dt)

        raw_live: dict[str, Any] = {}
        if not self.no_spoiler_mode:
            fetched = await self._fetch_json(self.meta["timing_feed"])
            if not isinstance(fetched, dict):
                fetched = await self._fetch_json(self.meta["timing_fallback"])
            if isinstance(fetched, dict):
                raw_live = fetched

        snap = self._parse_live(raw_live, now_dt)
        if snap["session_status"] in ("live", "pre"):
            self.update_interval = timedelta(seconds=max(5, self.poll_interval))
            return self._apply_delay_buffer(snap)

        self.update_interval = _IDLE_INTERVAL
        return snap
