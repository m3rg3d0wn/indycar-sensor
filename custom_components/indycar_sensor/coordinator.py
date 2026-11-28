"""DataUpdateCoordinator for IndyCar Sensor (IndyCar Race Control + ESPN + Custom URL + Demo Mode)."""
from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone
import logging
import time
from typing import Any
import unicodedata

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (
    CAR_COLORS,
    CONF_CUSTOM_FEED_URL,
    CONF_DATA_SOURCE,
    CONF_LIVE_DELAY,
    CONF_POLL_INTERVAL,
    CONF_SERIES,
    DEFAULT_DATA_SOURCE,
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


def _norm_key(s: str | None) -> str:
    txt = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode("ascii")
    return " ".join(txt.lower().split())


def _norm_engine(raw: str | None, equipment: str | None = None) -> tuple[str, str]:
    key = str(raw or "").strip().lower()
    if key in ENGINE_MAP:
        return ENGINE_MAP[key]
    eq = str(equipment or "").upper()
    if "/H/" in eq:
        return ("HONDA", "#E10600")
    if "/C/" in eq:
        return ("CHEVY", "#FFD400")
    return (key.upper() or "INDY", "#8A8F9C")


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
    clean = "".join(ch for ch in unicodedata.normalize("NFKD", last).encode("ascii", "ignore").decode("ascii") if ch.isalpha())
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


def _norm_track_type(raw_type: str | None, name: str | None = None) -> str:
    rt = str(raw_type or "").strip().upper()
    if rt in ("OV", "OVAL", "SS", "SO"):
        return "OVAL"
    if rt in ("SC", "ST", "STREET"):
        return "STREET"
    if rt in ("RC", "ROAD"):
        return "ROAD"
    n = str(name or "").lower()
    if "road course" in n or " rc" in n or "grand prix of indianapolis" in n:
        return "ROAD"
    if any(k in n for k in ("indianapolis motor speedway", "indy 500", "gateway", "iowa", "milwaukee", "nashville superspeedway", "texas", "phoenix", "oval", "speedway")):
        return "OVAL"
    if any(k in n for k in ("st. petersburg", "long beach", "detroit", "toronto", "arlington", "street")):
        return "STREET"
    return "ROAD"


def _norm_session_type(raw: str | None) -> str:
    s = str(raw or "").strip().upper()
    return {"P": "Practice", "Q": "Qualifying", "R": "Race", "W": "Warmup"}.get(s, raw or "Race")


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
        "data_source": "demo",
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
    """Coordinator polling IndyCar Race Control, ESPN, or Custom JSON URL with TV delay & Demo Mode."""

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
        self.data_source: str = str(
            entry.options.get(CONF_DATA_SOURCE, entry.data.get(CONF_DATA_SOURCE, DEFAULT_DATA_SOURCE))
        )
        self.custom_feed_url: str = str(
            entry.options.get(CONF_CUSTOM_FEED_URL, entry.data.get(CONF_CUSTOM_FEED_URL, ""))
        ).strip()
        self.demo_mode: bool = False
        self.demo_flag: str = "Auto Cycle"
        self.no_spoiler_mode: bool = False

        self._demo_tick: int = 0
        self._buffer: deque[tuple[float, dict[str, Any]]] = deque(maxlen=120)
        self._static_ts: float = 0.0
        self._espn_events: list[dict[str, Any]] = []
        self._espn_standings: list[dict[str, Any]] = []
        self._drivers_by_num: dict[str, dict[str, Any]] = {}
        self._drivers_by_name: dict[str, dict[str, Any]] = {}

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.series_key}",
            update_interval=timedelta(seconds=self.poll_interval),
        )

    async def _fetch_json(self, url: str) -> Any:
        session = async_get_clientsession(self.hass)
        try:
            async with session.get(url, timeout=12, headers={"User-Agent": "Mozilla/5.0"}) as resp:
                if resp.status != 200:
                    return None
                return await resp.json(content_type=None)
        except (ClientError, TimeoutError, ValueError) as err:
            _LOGGER.debug("IndyCar fetch error for %s: %s", url, err)
            return None

    async def _refresh_static_feeds(self, now_dt: datetime) -> None:
        if time.monotonic() - self._static_ts < _STATIC_CACHE_SECONDS and (self._espn_events or self._drivers_by_num):
            return

        # Fetch official Race Control drivers roster (handles nested {"drivers": {"driver": [...]}})
        if self.data_source in ("auto", "indycar_rc", "custom_url"):
            drv_raw = await self._fetch_json(self.meta["drivers_feed"])
            if not drv_raw and self.series_key == "indynxt":
                drv_raw = await self._fetch_json(SERIES_META["indycar"]["drivers_feed"])
            if isinstance(drv_raw, dict):
                drv_box = drv_raw.get("drivers")
                entries = drv_box.get("driver") if isinstance(drv_box, dict) else (drv_box or drv_raw.get("Entries") or [])
                for d in entries if isinstance(entries, list) else []:
                    if not isinstance(d, dict):
                        continue
                    num = str(d.get("number") or d.get("Number") or d.get("CarNumber") or "").strip()
                    nm = d.get("name") or f"{d.get('firstname', '')} {d.get('lastname', '')}".strip()
                    if num:
                        self._drivers_by_num[num] = d
                    if nm:
                        self._drivers_by_name[_norm_key(nm)] = d

        # Fetch ESPN public IndyCar schedule & standings
        if self.series_key == "indycar" or self.data_source == "espn":
            sb = await self._fetch_json(ESPN_SCOREBOARD_URL.format(year=now_dt.year))
            events = (sb or {}).get("events") if isinstance(sb, dict) else None
            if not events:
                sb_prev = await self._fetch_json(ESPN_SCOREBOARD_URL.format(year=now_dt.year - 1))
                events = (sb_prev or {}).get("events") if isinstance(sb_prev, dict) else []
            if isinstance(events, list):
                self._espn_events = events

            st = await self._fetch_json(ESPN_STANDINGS_URL)
            if isinstance(st, dict):
                for ch in st.get("children") or []:
                    entries = ((ch.get("standings") or {}).get("entries")) or []
                    if entries:
                        self._espn_standings = entries
                        break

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

    def _build_espn_static(self, now_dt: datetime, live_flag: str = "INACTIVE", sess_status: str = "idle") -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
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
                    "track_type": _norm_track_type(None, f"{ev_name} {venue}"),
                    "completed": completed,
                }
            )
            if completed:
                last_ev = {"round": idx + 1, "event": ev}
            elif not next_ev and (not ev_dt or ev_dt > now_dt - timedelta(hours=6)):
                next_ev = {"round": idx + 1, "event": ev}

        if not next_ev and self._espn_events:
            next_ev = {"round": len(self._espn_events), "event": self._espn_events[-1]}

        next_race_obj: dict[str, Any] = {
            "round": 0, "total_races": len(season_races), "race_name": self.meta["label"],
            "track_name": "", "track_location": "", "track_type": "ROAD", "track_length": 0,
            "scheduled_laps": 0, "scheduled_distance": 0, "race_date_utc": "", "tv_broadcaster": "", "schedule": [],
        }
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
                "track_type": _norm_track_type(None, f"{ev_name} {v_name}"),
                "track_length": 0,
                "scheduled_laps": 0,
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
                d_meta = self._drivers_by_name.get(_norm_key(nm), {})
                num = str(d_meta.get("number") or ath.get("jersey") or c_idx + 1)
                _, eng_col = _norm_engine(d_meta.get("engine"))
                col, acc = _car_colors(num, eng_col)
                last_results.append(
                    {
                        "position": c_idx + 1,
                        "car_number": num,
                        "full_name": nm,
                        "tla": ath.get("abbreviation") or _tla(nm, num),
                        "color": col,
                        "accent": acc,
                        "delta": "Winner" if c_idx == 0 else "",
                    }
                )

        standings: list[dict[str, Any]] = []
        eng_totals: dict[str, dict[str, Any]] = {}
        lead_pts = 0
        for idx, row in enumerate(self._espn_standings[:15]):
            ath = row.get("athlete") or {}
            nm = ath.get("displayName") or "Driver"
            stats = {s.get("name"): s.get("value") for s in (row.get("stats") or [])}
            pts = int(stats.get("championshipPts") or stats.get("points") or 0)
            wins = int(stats.get("wins") or 0)
            if idx == 0:
                lead_pts = pts
            d_meta = self._drivers_by_name.get(_norm_key(nm), {})
            num = str(d_meta.get("number") or ath.get("jersey") or idx + 1)
            eng, eng_col = _norm_engine(d_meta.get("engine"))
            col, _ = _car_colors(num, eng_col)
            standings.append(
                {
                    "position": idx + 1,
                    "car_number": num,
                    "full_name": nm,
                    "tla": ath.get("abbreviation") or _tla(nm, num),
                    "engine": eng,
                    "color": col,
                    "points": pts,
                    "wins": wins,
                    "delta": pts - lead_pts if idx > 0 else 0,
                }
            )
            if eng in ("CHEVY", "HONDA"):
                em = {"CHEVY": ("Chevrolet", "CHV", "#FFD400"), "HONDA": ("Honda", "HON", "#E10600")}[eng]
                b = eng_totals.setdefault(eng, {"engine": em[0], "short": em[1], "color": em[2], "points": 0, "wins": 0})
                b["points"] += pts
                b["wins"] += wins

        engine_standings = [
            dict(item, position=i + 1)
            for i, item in enumerate(sorted(eng_totals.values(), key=lambda x: (-x["points"], -x["wins"])))
        ]
        last_race_obj = {
            "round": last_round,
            "race_name": last_race_name,
            "race_date_utc": last_race_date,
            "winner": last_results[0]["full_name"] if last_results else "",
            "results": last_results,
        }
        return next_race_obj, last_race_obj, standings, engine_standings, season_races

    def _parse_espn_live(self, sb: dict[str, Any], now_dt: datetime) -> dict[str, Any]:
        """Parse ESPN IndyCar scoreboard as standalone or fallback live feed."""
        events = (sb.get("events") if isinstance(sb, dict) else None) or self._espn_events
        live_ev = None
        for ev in events or []:
            if str(((ev.get("status") or {}).get("type") or {}).get("state") or "").lower() == "in":
                live_ev = ev
                break

        flag_str = "INACTIVE"
        sess_status = "idle"
        top_three: list[dict[str, Any]] = []
        race_name = ""
        track_name = ""

        if live_ev:
            sess_status = "live"
            comp = (live_ev.get("competitions") or [{}])[0]
            detail = str(((live_ev.get("status") or {}).get("type") or {}).get("detail") or "").lower()
            flag_str = "YELLOW" if "yellow" in detail or "caution" in detail else ("RED" if "red" in detail else ("WHITE" if "final" in detail or "white" in detail else "GREEN"))
            race_name = live_ev.get("name") or ""
            track_name = (comp.get("venue") or {}).get("fullName") or ""
            for idx, c_row in enumerate((comp.get("competitors") or [])[:3]):
                ath = c_row.get("athlete") or {}
                nm = ath.get("displayName") or "Driver"
                d_meta = self._drivers_by_name.get(_norm_key(nm), {})
                num = str(d_meta.get("number") or ath.get("jersey") or idx + 1)
                eng, eng_col = _norm_engine(d_meta.get("engine"))
                col, acc = _car_colors(num, eng_col)
                top_three.append(
                    {
                        "position": idx + 1,
                        "car_number": num,
                        "full_name": nm,
                        "tla": ath.get("abbreviation") or _tla(nm, num),
                        "team": d_meta.get("team") or "",
                        "engine": eng,
                        "color": col,
                        "color_rgb": _hex_to_rgb(col),
                        "accent": acc,
                        "tyre": "PRIMARY",
                        "tyre_color": "#D4D8E2",
                        "p2p_remaining": 0,
                        "p2p_active": False,
                        "last_lap_speed": "",
                        "delta": "LEAD" if idx == 0 else "",
                        "pit_stops": 0,
                    }
                )

        next_race_obj, last_race_obj, standings, engine_standings, season_races = self._build_espn_static(now_dt, flag_str, sess_status)
        race_name = race_name or next_race_obj["race_name"]
        track_name = track_name or next_race_obj["track_name"]
        track_type = _norm_track_type(None, f"{race_name} {track_name}")
        return {
            "demo_mode": False,
            "data_source": "espn",
            "series": self.series_key,
            "series_label": self.meta["label"],
            "flag_status": flag_str,
            "session_status": sess_status,
            "run_name": race_name,
            "run_type": "Race",
            "race_name": race_name,
            "track_name": track_name,
            "track_type": track_type,
            "track_length": 0,
            "lap_number": 0,
            "laps_in_race": 0,
            "laps_to_go": 0,
            "cautions": 0,
            "lead_changes": 0,
            "race_control": f"{flag_str} FLAG · ESPN LIVE" if sess_status == "live" else "",
            "top_three": top_three,
            "next_race": next_race_obj,
            "last_race": last_race_obj,
            "driver_standings": standings,
            "engine_standings": engine_standings,
            "season_races": season_races,
        }

    def _parse_live(self, raw: dict[str, Any], now_dt: datetime, source_tag: str = "indycar_rc") -> dict[str, Any]:
        # Live-verified timingscoring-ris.json camelCase + legacy PascalCase compatibility
        ts_obj = raw.get("timing_results") or raw.get("TimingResults") or raw if isinstance(raw, dict) else {}
        hb = ts_obj.get("heartbeat") or ts_obj.get("Heartbeat") or ts_obj if isinstance(ts_obj, dict) else {}

        # IndyCar Race Control heartbeat.Series uses "I" (NTT INDYCAR) and "L" (INDY NXT / Lights)
        raw_ser = str(hb.get("Series") or hb.get("series") or "").strip().upper()
        series_mismatch = False
        if raw_ser:
            is_nxt_feed = raw_ser == "L" or "NXT" in raw_ser or "LIGHT" in raw_ser
            if self.series_key == "indynxt" and not is_nxt_feed:
                series_mismatch = True
            elif self.series_key == "indycar" and is_nxt_feed:
                series_mismatch = True

        raw_flag = None if series_mismatch else (hb.get("currentFlag") or hb.get("FlagStatus") or hb.get("flagStatus") or hb.get("SessionStatus"))
        flag_str = _norm_flag(raw_flag)
        items = [] if series_mismatch else (ts_obj.get("Item") or ts_obj.get("entries") or ts_obj.get("Entries") or [])

        sorted_items = (
            sorted(items, key=lambda x: int(x.get("overallRank") or x.get("rank") or x.get("liveRank") or x.get("OverallRank") or x.get("Position") or 999))
            if isinstance(items, list) and items
            else []
        )
        lead_laps = int(sorted_items[0].get("laps") or 0) if sorted_items else 0
        lap = 0 if series_mismatch else int(hb.get("lapNumber") or hb.get("LapNumber") or hb.get("CurrentLap") or lead_laps or 0)
        total_laps = 0 if series_mismatch else int(hb.get("totalLaps") or hb.get("TotalLaps") or hb.get("ScheduledLaps") or 0)
        laps_to_go = max(0, total_laps - lap) if total_laps else 0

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
        for idx, item in enumerate(sorted_items[:3]):
            num = str(item.get("no") or item.get("No") or item.get("CarNumber") or item.get("number") or "").strip()
            meta_d = self._drivers_by_num.get(num, {})
            first = item.get("firstName") or item.get("FirstName") or meta_d.get("firstname") or ""
            last = item.get("lastName") or item.get("LastName") or meta_d.get("lastname") or ""
            full_name = f"{first} {last}".strip() or item.get("DriverName") or meta_d.get("name") or f"Car #{num}"
            eng, eng_col = _norm_engine(item.get("Engine") or meta_d.get("engine"), item.get("equipment"))
            col, acc = _car_colors(num, eng_col)
            tyre, tyre_col = _norm_tyre(item.get("Tire") or item.get("TireType") or item.get("tire"))
            p2p_rem = int(float(item.get("OverTake_Remain") or item.get("OverTakeRemaining") or item.get("P2PRemaining") or 0))
            p2p_act = bool(item.get("OverTakeActive") or item.get("P2PActive") or item.get("overtakeActive") or False)
            pos = int(item.get("overallRank") or item.get("rank") or item.get("OverallRank") or idx + 1)
            gap_raw = item.get("gap") or item.get("diff") or item.get("liveGap") or item.get("Gap") or ""
            delta = "LEAD" if pos == 1 else (f"-{gap_raw}s" if gap_raw and not str(gap_raw).startswith("-") else str(gap_raw))
            spd_raw = item.get("LastSpeed") or item.get("lastSpeed") or item.get("LastLapSpeed") or ""
            top_three.append(
                {
                    "position": pos,
                    "car_number": num,
                    "full_name": full_name,
                    "tla": _tla(full_name, num),
                    "team": item.get("team") or item.get("Team") or meta_d.get("team") or "",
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
                    "pit_stops": int(item.get("pitStops") or item.get("PitStops") or 0),
                }
            )

        next_race_obj, last_race_obj, standings, engine_standings, season_races = self._build_espn_static(now_dt, flag_str, sess_status)
        if total_laps and not next_race_obj.get("scheduled_laps"):
            next_race_obj["scheduled_laps"] = total_laps

        flag_counts = hb.get("flagCounts") if isinstance(hb.get("flagCounts"), dict) else {}
        cautions = 0 if series_mismatch else (len(flag_counts.get("yellow") or []) or int(hb.get("NumberOfCautions") or hb.get("Cautions") or 0))
        lead_changes = 0 if series_mismatch else int(hb.get("leadChanges") or hb.get("LeadChanges") or 0)
        race_name = (None if series_mismatch else (hb.get("eventName") or hb.get("EventName") or hb.get("SessionName"))) or next_race_obj["race_name"]
        track_name = (None if series_mismatch else (hb.get("trackName") or hb.get("TrackName"))) or next_race_obj["track_name"]
        track_len = (None if series_mismatch else hb.get("trackLength")) or next_race_obj.get("track_length") or 0
        track_type = _norm_track_type(None if series_mismatch else hb.get("trackType"), f"{race_name} {track_name}")
        run_type = _norm_session_type(None if series_mismatch else hb.get("SessionType"))

        return {
            "demo_mode": False,
            "data_source": source_tag,
            "series": self.series_key,
            "series_label": self.meta["label"],
            "flag_status": flag_str,
            "session_status": sess_status,
            "run_name": race_name,
            "run_type": run_type,
            "race_name": race_name,
            "track_name": track_name,
            "track_type": track_type,
            "track_length": track_len,
            "lap_number": lap,
            "laps_in_race": total_laps,
            "laps_to_go": laps_to_go,
            "cautions": cautions,
            "lead_changes": lead_changes,
            "race_control": f"{flag_str} FLAG · LAP {lap}{('/' + str(total_laps)) if total_laps else ''}" if sess_status == "live" else "",
            "top_three": top_three,
            "next_race": next_race_obj,
            "last_race": last_race_obj,
            "driver_standings": standings,
            "engine_standings": engine_standings,
            "season_races": season_races,
        }

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch latest data from the configured IndyCar live feed source or Demo Mode."""
        if self.demo_mode:
            self._demo_tick += 1
            self.update_interval = timedelta(seconds=max(5, self.poll_interval))
            return _build_demo_snapshot(self.series_key, self.demo_flag, self._demo_tick)

        now_dt = datetime.now(timezone.utc)
        await self._refresh_static_feeds(now_dt)

        if self.data_source == "espn":
            sb = {} if self.no_spoiler_mode else (await self._fetch_json(ESPN_SCOREBOARD_URL.format(year=now_dt.year)) or {})
            snap = self._parse_espn_live(sb if isinstance(sb, dict) else {}, now_dt)
            if snap["session_status"] in ("live", "pre"):
                self.update_interval = timedelta(seconds=max(5, self.poll_interval))
                return self._apply_delay_buffer(snap)
            self.update_interval = _IDLE_INTERVAL
            return snap

        raw_live: dict[str, Any] = {}
        live_url = self.custom_feed_url if (self.data_source == "custom_url" and self.custom_feed_url) else self.meta["timing_feed"]
        fetched = None
        if not self.no_spoiler_mode:
            fetched = await self._fetch_json(live_url)
            if not isinstance(fetched, dict) and self.data_source != "custom_url":
                fetched = await self._fetch_json(self.meta["timing_fallback"])
            if isinstance(fetched, dict):
                raw_live = fetched

        if self.data_source == "auto" and fetched is None:
            sb = {} if self.no_spoiler_mode else (await self._fetch_json(ESPN_SCOREBOARD_URL.format(year=now_dt.year)) or {})
            snap = self._parse_espn_live(sb if isinstance(sb, dict) else {}, now_dt)
        else:
            src_tag = "custom_url" if self.data_source == "custom_url" else "indycar_rc"
            snap = self._parse_live(raw_live, now_dt, src_tag)

        if snap["session_status"] in ("live", "pre"):
            self.update_interval = timedelta(seconds=max(5, self.poll_interval))
            return self._apply_delay_buffer(snap)

        self.update_interval = _IDLE_INTERVAL
        return snap
