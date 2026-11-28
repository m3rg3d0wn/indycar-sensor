"""Constants for the IndyCar Sensor integration."""
from __future__ import annotations

DOMAIN = "indycar_sensor"
PLATFORMS = ["sensor", "switch", "select", "number"]

CONF_SERIES = "series"
CONF_LIVE_DELAY = "live_delay"
CONF_POLL_INTERVAL = "poll_interval"
CONF_DATA_SOURCE = "data_source"
CONF_CUSTOM_FEED_URL = "custom_feed_url"

DEFAULT_LIVE_DELAY = 0
DEFAULT_POLL_INTERVAL = 10
DEFAULT_DATA_SOURCE = "auto"

DATA_SOURCE_OPTIONS = {
    "auto": "Auto (IndyCar Race Control + ESPN fallback)",
    "indycar_rc": "Official IndyCar Race Control (indycar.blob.core.windows.net)",
    "espn": "ESPN Public IndyCar API (site.api.espn.com)",
    "custom_url": "Custom JSON Feed / Self-Hosted Proxy URL",
}

SERIES_META = {
    "indycar": {
        "name": "IndyCar",
        "label": "NTT INDYCAR SERIES",
        "short": "IndyCar",
        "drivers_feed": "https://indycar.blob.core.windows.net/racecontrol/driversfeed.json",
        "timing_feed": "https://indycar.blob.core.windows.net/racecontrol/timingscoring-ris.json",
        "timing_fallback": "https://indycar.blob.core.windows.net/racecontrol/timingscoring.json",
    },
    "indynxt": {
        "name": "Indy NXT",
        "label": "INDY NXT by Firestone",
        "short": "INDY NXT",
        "drivers_feed": "https://indycar.blob.core.windows.net/racecontrol/driversfeed_fil.json",
        "timing_feed": "https://indycar.blob.core.windows.net/racecontrol/timingscoring-ris.json",
        "timing_fallback": "https://indycar.blob.core.windows.net/racecontrol/timingscoring.json",
    },
}

ESPN_SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/racing/irl/scoreboard?season={year}"
ESPN_STANDINGS_URL = "https://site.web.api.espn.com/apis/v2/sports/racing/irl/standings"

FLAG_NORMALIZE = {
    "green": "GREEN",
    "yellow": "YELLOW",
    "caution": "YELLOW",
    "full course yellow": "YELLOW",
    "red": "RED",
    "white": "WHITE",
    "checkered": "CHECKERED",
    "chequered": "CHECKERED",
    "finish": "CHECKERED",
    "warmup": "WARMUP",
    "inactive": "INACTIVE",
    "cold": "INACTIVE",
    "1": "GREEN",
    "2": "YELLOW",
    "3": "RED",
    "4": "CHECKERED",
}

DEMO_FLAGS = ["Auto Cycle", "Green", "Caution", "Red", "White", "Checkered"]

ENGINE_MAP = {
    "chevrolet": ("CHEVY", "#FFD400"),
    "chevy": ("CHEVY", "#FFD400"),
    "chv": ("CHEVY", "#FFD400"),
    "c": ("CHEVY", "#FFD400"),
    "honda": ("HONDA", "#E10600"),
    "hon": ("HONDA", "#E10600"),
    "h": ("HONDA", "#E10600"),
}

TYRE_MAP = {
    "primary": ("PRIMARY", "#D4D8E2"),
    "black": ("PRIMARY", "#D4D8E2"),
    "p": ("PRIMARY", "#D4D8E2"),
    "alternate": ("ALTERNATE", "#22C55E"),
    "green": ("ALTERNATE", "#22C55E"),
    "red": ("ALTERNATE", "#E10600"),
    "a": ("ALTERNATE", "#22C55E"),
    "rain": ("RAIN", "#3B82F6"),
    "wet": ("RAIN", "#3B82F6"),
    "w": ("RAIN", "#3B82F6"),
}

# Iconic IndyCar car-number livery palette (fallback to engine color)
CAR_COLORS = {
    "2": ("#E10600", "#FFFFFF"),    # Josef Newgarden (Penske)
    "3": ("#FFD400", "#14161C"),    # Scott McLaughlin (Penske)
    "5": ("#FF6A00", "#14161C"),    # Pato O'Ward (Arrow McLaren)
    "6": ("#FF6A00", "#007AC2"),    # Nolan Siegel (Arrow McLaren)
    "7": ("#FF6A00", "#FFFFFF"),    # Christian Lundgaard (Arrow McLaren)
    "8": ("#0057B8", "#FFD400"),    # Kyffin Simpson (Ganassi)
    "9": ("#F47600", "#0057B8"),    # Scott Dixon (Ganassi)
    "10": ("#FFD400", "#E10600"),   # Alex Palou (Ganassi DHL)
    "12": ("#181A22", "#E10600"),   # Will Power (Penske)
    "14": ("#1D4ED8", "#FFFFFF"),   # Santino Ferrucci (Foyt)
    "15": ("#229971", "#FFFFFF"),   # Graham Rahal (RLL)
    "26": ("#FFD400", "#14161C"),   # Colton Herta (Andretti Gainbridge)
    "27": ("#E10600", "#14161C"),   # Kyle Kirkwood (Andretti)
    "28": ("#007AC2", "#FFFFFF"),   # Marcus Ericsson (Andretti)
    "45": ("#2563EB", "#EF4444"),   # Louis Foster (RLL)
    "60": ("#EC4899", "#14161C"),   # Felix Rosenqvist (Meyer Shank)
    "66": ("#00A1E8", "#FFFFFF"),   # Marcus Armstrong (Meyer Shank)
}
