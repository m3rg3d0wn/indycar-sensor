# IndyCar Sensor for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=flat-square)](https://hacs.xyz/)
[![GitHub Release](https://img.shields.io/github/v/release/m3rg3d0wn/indycar-sensor?style=flat-square&color=E10600)](https://github.com/m3rg3d0wn/indycar-sensor/releases)
[![Support me on Ko-fi](https://img.shields.io/badge/Ko--fi-Support%20me-FF5E5B?style=flat-square&logo=ko-fi&logoColor=white)](https://ko-fi.com/M3rg3d0wn)

A HACS custom integration that brings live **NTT INDYCAR SERIES** and **INDY NXT by Firestone** telemetry, track flags, Push-to-Pass (P2P), Firestone tyre compounds, schedules, and standings into Home Assistant — using IndyCar Race Control & ESPN public JSON feeds with **zero API keys required**.

Designed to pair seamlessly with **[Pit Lane Card](https://github.com/m3rg3d0wn/Pit-Lane)** and the **IndyCar Race & Caution Lights** TV backlight Blueprint.

![Pit Lane Dashboard powered by IndyCar Sensor](pit-lane-live.png)

| Caution Flag + Pace Car + TV Backlight | Built-in Demo Mode, Live Delay & Spoiler Shield |
| :---: | :---: |
| ![Pit Lane Caution](pit-lane-caution.png) | ![Pit Lane Settings Drawer](pit-lane-settings-drawer.png) |

## Live Feed Data Source Options

When adding or configuring **IndyCar Sensor** in Home Assistant (**Settings → Devices & Services → IndyCar Sensor → Configure**), you can choose how to capture live IndyCar data (zero API keys required):

| Option | Source | Best For |
| --- | --- | --- |
| **Auto *(Recommended)*** | IndyCar Race Control + automatic ESPN fallback | Best reliability: live Race Control flags, Push-to-Pass (P2P), and Firestone tyre compounds with automatic fallback to ESPN if unreachable. |
| **Official IndyCar Race Control** | `https://indycar.blob.core.windows.net/racecontrol/timingscoring-ris.json` | Direct live Race Control telemetry (NTT INDYCAR SERIES & INDY NXT), flags, gaps, P2P, and tyres. |
| **ESPN Public IndyCar API** | `https://site.api.espn.com/apis/site/v2/sports/racing/irl/scoreboard` & `site.web.api.espn.com/.../standings` | Great public alternative for schedules, standings, and live status if Azure blob endpoints are blocked on your network. |
| **Custom JSON Feed / Proxy URL** | Any user-provided `http(s)://` URL | Advanced users running a local replay server, self-hosted telemetry proxy, or MyLaps/RIS relay. |

## Features

- **All Indy Support:** Add **NTT INDYCAR SERIES** and/or **INDY NXT by Firestone** simultaneously via UI config flow (`indycar_*` and `indy_nxt_*` entity prefixes).
- **Live Track Flags:** `GREEN`, `YELLOW` (Full-Course Caution), `RED`, `WHITE` (Final Lap!), `CHECKERED`, `WARMUP`, and `INACTIVE`.
- **IndyCar-Specific Telemetry:** Lap count, laps to go, **Oval / Road / Street** track type, cautions, lead changes, live Top 3 running order with **Firestone tyre compounds** (`PRIMARY`, `ALTERNATE`, `RAIN`), **Push-to-Pass (P2P)** seconds remaining & active flag, **Chevy / Honda** engine makes, and RGB livery colors (`color_rgb`).
- **Live TV Broadcast Delay:** Built-in ring buffer (`0–300s`) so your dashboard and TV caution lights stay synced with streaming broadcasts.
- **Built-in Demo / Test Mode:** Turn on `switch.indycar_demo_mode` (or `switch.indy_nxt_demo_mode`) and pick `Auto Cycle`, `Green`, `Caution`, `Red`, `White`, or `Checkered` anytime during the offseason!
- **Live No-Spoiler Mode:** Pauses live telemetry polling during sessions so neither your card nor your TV backlight spoils a recorded race.

## Installation via HACS

1. Open **HACS → Integrations → ⋮ → Custom repositories**.
2. Add `https://github.com/m3rg3d0wn/indycar-sensor` with category **Integration**.
3. Download **IndyCar Sensor** and restart Home Assistant.
4. Go to **Settings → Devices & Services → Add Integration → IndyCar Sensor**.
5. Pick **NTT INDYCAR SERIES** (and repeat to add **INDY NXT by Firestone** too!).

## Entities Created (per series)

Prefix is `indycar` for NTT INDYCAR SERIES or `indy_nxt` for INDY NXT:

| Entity | Description |
| --- | --- |
| `sensor.<prefix>_flag_status` | `GREEN`, `YELLOW`, `RED`, `WHITE`, `CHECKERED`, `WARMUP`, `INACTIVE` + track type, cautions & lead changes |
| `sensor.<prefix>_session_status` | `pre`, `live`, `finished`, `idle` |
| `sensor.<prefix>_lap_count` | Current lap + `laps_in_race`, `laps_to_go` |
| `sensor.<prefix>_top_three_p1..p3` | Live P1 / P2 / P3 driver, car #, engine, Firestone tyre, P2P remaining/active, speed & gap |
| `sensor.<prefix>_next_race` | Next race UTC timestamp, track details & weekend schedule |
| `sensor.<prefix>_last_race_results` | Last race winner & podium |
| `sensor.<prefix>_driver_standings` | Championship standings + Chevy vs. Honda engine standings |
| `sensor.<prefix>_season_schedule` | Full season race calendar |
| `switch.<prefix>_demo_mode` | Simulated live race for offseason testing |
| `select.<prefix>_demo_flag` | `Auto Cycle`, `Green`, `Caution`, `Red`, `White`, `Checkered` |
| `switch.<prefix>_no_spoiler_mode` | Pause live telemetry & lights |
| `number.<prefix>_live_delay` | Broadcast delay buffer (`0–300s`) |

## Companion Dashboard Card & TV Backlight Blueprint

Install **[Pit Lane Card](https://github.com/m3rg3d0wn/Pit-Lane)** via HACS for an animated floodlit Brickyard/Pagoda scene with Dallara Aeroscreen IndyCars, flashing Pace Car under caution, customizable Spoiler Shield, and 1-click Race & Caution Lights Blueprint!

---

## Complete Home Assistant Motorsport Suite

Love race-day dashboards & synced TV backlights? Check out the full trilogy:

| Series | Dashboard Card & Race Lights Blueprint | Sensor Integration |
| --- | --- | --- |
| **Formula 1** | [**Pit Wall (F1)**](https://github.com/m3rg3d0wn/Pit-Wall) | [`Nicxe/f1_sensor`](https://github.com/Nicxe/f1_sensor) |
| **NASCAR (Cup / Xfinity / Truck)** | [**Pit Road (NASCAR)**](https://github.com/m3rg3d0wn/Pit-Road) | [**`nascar-sensor`**](https://github.com/m3rg3d0wn/nascar-sensor) *(no API key)* |
| **IndyCar (NTT INDYCAR & INDY NXT)** | [**Pit Lane (IndyCar)**](https://github.com/m3rg3d0wn/Pit-Lane) | [**`indycar-sensor`**](https://github.com/m3rg3d0wn/indycar-sensor) *(no API key)* |

---

## Disclaimer & Terms of Use


- **Unofficial Community Project:** This is a free, open-source, non-commercial hobbyist integration for personal Home Assistant dashboards. It is **not** affiliated with, endorsed by, or sponsored by INDYCAR, Penske Entertainment, Firestone, or ESPN. All trademarks, series names, team names, and driver names belong to their respective owners.
- **No Data Hosting or Redistribution:** This project runs strictly locally inside your own Home Assistant instance and does not host, proxy, rebroadcast, or redistribute any live telemetry, audio, or video.
- **Third-Party Feed Terms:** Users choose their own data source (`Auto`, `IndyCar Race Control`, `ESPN`, a self-hosted/licensed `Custom JSON Feed URL`, or offline `Demo Mode`) and are solely responsible for ensuring their usage complies with the Terms of Use of whichever data source they configure.
- **No Warranty:** Third-party public endpoints are undocumented and may change, rate-limit, or become unavailable without notice.
