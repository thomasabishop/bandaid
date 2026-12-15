import math
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.color import Color
from textual.containers import Horizontal, Vertical
from textual.theme import Theme
from textual.widgets import Digits, Static
from textual.worker import get_current_worker
from textual_plotext import PlotextPlot

PALETTES = {
    "monokai_dimmed": {
        "background": "#1e1e1e",
        "foreground": "#c5c8c6",
        "dim": "#9a9b99",
        "border": "#505050",
        "title": "#d0b344",
        "freq": "#ce6700",
        "rx": "#9aa83a",
        "rx_border": "#505050",
        "tx": "#c7444a",
        "tx_text": "#f8f8f2",
        "meter_high": "#ce6700",
        "marker": "#d0b344",
        "plot": "#6089b4",
        "segments": {
            "all_modes": "#c5c8c6",
            "beacon": "#d0b344",
            "cw": "#6089b4",
            "cw_mgm": "#8080ff",
            "data": "#9872a2",
            "data_ssb": "#8c6bc8",
            "fm": "#9aa83a",
            "fm_repeater_input": "#86b42b",
            "fm_repeater_output": "#56adbc",
            "fm_simplex": "#9aa83a",
            "narrowband": "#408080",
            "satellite": "#c4265e",
            "ssb": "#d08442",
        },
    },
    "phosphor": {
        "background": "#000000",
        "foreground": "#33ff66",
        "dim": "#1a7a33",
        "border": "#1a7a33",
        "title": "#33ff66",
        "freq": "#33ff66",
        "rx": "#33ff66",
        "rx_border": "#33ff66",
        "tx": "#ff4433",
        "tx_text": "#000000",
        "meter_high": "#ff4433",
        "marker": "#33ff66",
        "plot": "#33ff66",
        "segments": {},
    },
}


def make_theme(name, colours):
    return Theme(
        name=f"bandaid-{name}",
        primary=colours["title"],
        foreground=colours["foreground"],
        background=colours["background"],
        surface=colours["background"],
        panel=colours["background"],
        error=colours["tx"],
        dark=True,
        variables={
            "bandaid-dim": colours["dim"],
            "bandaid-border": colours["border"],
            "bandaid-title": colours["title"],
            "bandaid-freq": colours["freq"],
            "bandaid-rx-border": colours["rx_border"],
            "bandaid-tx": colours["tx"],
        },
    )

SIGNAL_HISTORY_LENGTH = 120
ID_INTERVAL_SECONDS = 15 * 60
CONFIG_PATH = Path(__file__).parent.parent / ".config.env"


def read_station_config(path):
    config = {}
    if not path.exists():
        return config
    for line in path.read_text().splitlines():
        if "=" in line and not line.strip().startswith("#"):
            key, value = line.split("=", 1)
            config[key.strip()] = value.strip().strip('"')
    return config


GREYLINE_WINDOW_MINUTES = 30


def grid_to_lat_lon(grid):
    # Centre of a 6-character Maidenhead locator, e.g. IO90PT.
    grid = grid.upper()
    lon = (ord(grid[0]) - ord("A")) * 20 - 180 + int(grid[2]) * 2 + (ord(grid[4]) - ord("A")) * 5 / 60 + 2.5 / 60
    lat = (ord(grid[1]) - ord("A")) * 10 - 90 + int(grid[3]) + (ord(grid[5]) - ord("A")) * 2.5 / 60 + 1.25 / 60
    return lat, lon


def sun_times_utc(lat, lon, date):
    # NOAA approximation; returns sunrise and sunset as minutes after midnight UTC.
    gamma = 2 * math.pi / 365 * (date.timetuple().tm_yday - 1)
    equation_of_time = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma)
        - 0.040849 * math.sin(2 * gamma)
    )
    declination = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma)
        + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma)
        + 0.00148 * math.sin(3 * gamma)
    )
    lat_radians = math.radians(lat)
    cos_hour_angle = math.cos(math.radians(90.833)) / (math.cos(lat_radians) * math.cos(declination)) - math.tan(
        lat_radians
    ) * math.tan(declination)
    if not -1 <= cos_hour_angle <= 1:
        return None
    hour_angle = math.degrees(math.acos(cos_hour_angle))
    sunrise = 720 - 4 * (lon + hour_angle) - equation_of_time
    sunset = 720 - 4 * (lon - hour_angle) - equation_of_time
    return sunrise, sunset


def format_minutes(minutes):
    minutes = int(round(minutes)) % (24 * 60)
    return f"{minutes // 60:02}:{minutes % 60:02}"


def format_elapsed(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes:02}:{seconds:02}"


def format_freq(freq):
    mhz = freq // 1_000_000
    khz = freq // 1_000 % 1_000
    hz = freq % 1_000
    return f"{mhz}.{khz:03}.{hz:03}"


def s_meter(db):
    # Hamlib STRENGTH is dB relative to S9; one S-unit is 6 dB.
    if db > 0:
        return f"S9+{db}"
    return f"S{max(0, 9 + db // 6)}"


def signal_bar(db, colours):
    # One cell per S-unit up to S9, then one per 10 dB over S9.
    cells = ["▮" if db >= (unit - 9) * 6 else "▯" for unit in range(1, 10)]
    cells += ["▮" if db >= over else "▯" for over in range(10, 70, 10)]
    return Text("".join(cells[:9]), style=colours["rx"]) + Text("".join(cells[9:]), style=colours["meter_high"])


SHORT_LABELS = {
    "all_modes": "ALL",
    "beacon": "BCN",
    "cw": "CW",
    "cw_mgm": "CW/MGM",
    "data": "DATA",
    "data_ssb": "DATA/SSB",
    "fm": "FM",
    "fm_repeater_input": "R-IN",
    "fm_repeater_output": "R-OUT",
    "fm_simplex": "FM",
    "narrowband": "NB",
    "satellite": "SAT",
    "ssb": "SSB",
}


def short_label(name):
    return SHORT_LABELS.get(name, name.upper())


def full_label(name):
    return name.upper().replace("_", " ")


def segment_colour(name, colours):
    return colours["segments"].get(name, colours["foreground"])


class BandPlan(Static):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.segments = []
        self.freq = None

    def update_plan(self, segments, freq):
        self.segments = segments
        self.freq = freq
        self.refresh()

    def render(self):
        colours = self.app.colours
        if not self.segments:
            return Text("NO BAND PLAN", style=colours["dim"], justify="center")

        width = self.size.width
        ranges = [(name, lo, hi) for segment in self.segments for name, (lo, hi) in segment.items()]
        band_lo = ranges[0][1]
        band_hi = ranges[-1][2]

        # Each segment gets room for its label if possible; the rest is shared by bandwidth.
        min_widths = [len(short_label(name)) + 2 for name, lo, hi in ranges]
        if sum(min_widths) > width - 1:
            min_widths = [2] * len(ranges)
        spare = max(0, width - 1 - sum(min_widths))
        widths = [minimum + int(spare * (hi - lo) / (band_hi - band_lo)) for minimum, (name, lo, hi) in zip(min_widths, ranges)]
        widest = max(range(len(ranges)), key=lambda index: ranges[index][2] - ranges[index][1])
        widths[widest] += max(0, width - 1 - sum(widths))

        starts = [0]
        for segment_width in widths:
            starts.append(starts[-1] + segment_width)
        line_width = starts[-1] + 1

        label_line = Text(" " * line_width)
        ruler_line = Text("━" * line_width)
        marker = [" "] * line_width
        freqs = [" "] * line_width
        detail = Text("OUTSIDE BAND PLAN", style=colours["dim"])

        for index, (name, lo, hi) in enumerate(ranges):
            start = starts[index]
            end = starts[index + 1]
            colour = segment_colour(name, colours)
            ruler_line.stylize(colour, start, end + 1)
            label = short_label(name)
            offset = start + (end - start - len(label) + 1) // 2
            label_fits = len(label) <= end - start - 1
            is_current = self.freq is not None and lo <= self.freq < hi
            if label_fits:
                label_line = label_line[:offset] + Text(label) + label_line[offset + len(label) :]
                label_line.stylize(f"reverse bold {colour}" if is_current else colour, offset, offset + len(label))
            if is_current:
                marker[start + round((self.freq - lo) / (hi - lo) * (end - start))] = "▲"
                detail = Text()
                detail.append(f" {full_label(name)} ", style=f"reverse bold {colour}")
                detail.append(f"  {lo / 1e6:.3f} - {hi / 1e6:.3f} MHz", style=colours["foreground"])

        ruler = list(ruler_line.plain)
        for index in range(len(ranges) + 1):
            ruler[starts[index]] = "┃"
        ruler_line = Text("".join(ruler), spans=ruler_line.spans)

        # Boundary frequencies: band top always shown, others skipped if they would overlap.
        top_text = f"{band_hi / 1e6:.3f}"
        top_column = line_width - len(top_text)
        freqs[top_column:] = top_text
        next_free = 0
        for index, (name, lo, hi) in enumerate(ranges):
            text = f"{lo / 1e6:.3f}"
            column = starts[index]
            if column >= next_free and column + len(text) < top_column:
                freqs[column : column + len(text)] = text
                next_free = column + len(text) + 1

        detail = Text(" " * max(0, line_width - len(detail))) + detail

        return Text("\n").join(
            [
                detail,
                Text(""),
                label_line,
                ruler_line,
                Text("".join(marker), style=f"bold {colours['marker']}"),
                Text("".join(freqs), style=colours["dim"]),
            ]
        )


class BandaidUI(App):
    CSS_PATH = "ui.tcss"
    BINDINGS = [("q", "quit", "Quit"), ("t", "next_palette", "Palette"), ("i", "identified", "Identified")]

    def __init__(self, backend, palette="monokai_dimmed"):
        super().__init__()
        self.backend = backend
        self.palette_name = palette
        self.colours = PALETTES[palette]
        self.signal_history = deque(maxlen=SIGNAL_HISTORY_LENGTH)
        self.last_info = None
        self.station = read_station_config(CONFIG_PATH)
        self.last_id_time = None
        for name, colours in PALETTES.items():
            self.register_theme(make_theme(name, colours))
        self.theme = f"bandaid-{palette}"

    def compose(self) -> ComposeResult:
        with Horizontal(id="station"):
            yield Static("", id="station-info")
            yield Static("", id="clock")
        with Horizontal(id="header"):
            with Vertical(id="tuning"):
                yield Digits("--.---.---", id="freq")
                yield Static("BAND ---", id="band")
            with Vertical(id="signal"):
                yield Static("--", id="sig")
                yield Static("", id="sigbar")
        yield BandPlan(id="bandplan")
        yield PlotextPlot(id="sigplot")

    def on_mount(self):
        self.query_one("#tuning").border_title = "TUNING"
        self.query_one("#signal").border_title = "SIGNAL"
        self.query_one("#bandplan").border_title = "BAND PLAN"
        self.query_one("#sigplot").border_title = "SIGNAL HISTORY"
        self.update_station_bar()
        self.set_interval(1, self.update_station_bar)
        self.poll_rig()

    @work(thread=True, exclusive=True)
    def poll_rig(self):
        worker = get_current_worker()
        for info in self.backend.run():
            if worker.is_cancelled:
                break
            self.call_from_thread(self.render_info, info)

    def action_next_palette(self):
        names = list(PALETTES)
        self.palette_name = names[(names.index(self.palette_name) + 1) % len(names)]
        self.colours = PALETTES[self.palette_name]
        self.theme = f"bandaid-{self.palette_name}"
        self.update_station_bar()
        if self.last_info:
            self.signal_history.pop()
            self.render_info(self.last_info)

    def action_identified(self):
        self.last_id_time = time.monotonic()
        self.update_station_bar()

    def update_station_bar(self):
        colours = self.colours
        info = Text()
        info.append(self.station.get("CALLSIGN", "NO CALLSIGN"), style=f"bold {colours['title']}")
        if self.last_id_time is not None:
            elapsed = time.monotonic() - self.last_id_time
            if elapsed >= ID_INTERVAL_SECONDS:
                info.append("  ")
                info.append(f" ID DUE {format_elapsed(elapsed)} ", style=f"bold {colours['tx_text']} on {colours['tx']}")
            else:
                info.append(f"  ID {format_elapsed(elapsed)}", style=colours["dim"])
        for label, key in [("", "MAIDENHEAD_GRID"), ("CQ ", "CQ_ZONE"), ("ITU ", "ITU_ZONE")]:
            if key in self.station:
                info.append("  ·  ", style=colours["dim"])
                info.append(f"{label}{self.station[key]}")
        self.query_one("#station-info", Static).update(info)
        now = datetime.now(timezone.utc)
        clock = Text()
        if "MAIDENHEAD_GRID" in self.station:
            lat, lon = grid_to_lat_lon(self.station["MAIDENHEAD_GRID"])
            sun_times = sun_times_utc(lat, lon, now.date())
            if sun_times:
                sunrise, sunset = sun_times
                now_minutes = now.hour * 60 + now.minute
                if min(abs(now_minutes - sunrise), abs(now_minutes - sunset)) <= GREYLINE_WINDOW_MINUTES:
                    clock.append(" GREYLINE ", style=f"bold {colours['background']} on {colours['marker']}")
                    clock.append("  ")
                clock.append("SUN ", style=colours["dim"])
                clock.append(f"↑{format_minutes(sunrise)} ↓{format_minutes(sunset)}")
                clock.append("  ·  ", style=colours["dim"])
        clock.append(f"{now:%H:%M:%S} UTC", style=f"bold {colours['foreground']}")
        self.query_one("#clock", Static).update(clock)

    def render_info(self, info):
        self.last_info = info
        if info["ptt"] and self.last_id_time is None:
            self.last_id_time = time.monotonic()
        freq = info["freq"]
        mode = info["mode"][0]

        self.query_one("#freq", Digits).update(format_freq(freq))

        band_line = Text()
        if info["band_name"]:
            band_line.append(info["band_name"].upper(), style=f"bold {self.colours['freq']}")
            band_line.append(f"  {info['band_hz_name']}  {mode}  ")
        else:
            band_line.append("OUT OF BAND", style=f"bold {self.colours['dim']}")
            band_line.append(f"  {mode}  ")
        background = self.colours["background"]
        if info["ptt"]:
            pill = Text(" TX ", style=f"bold {self.colours['tx_text']} on {self.colours['tx']}")
        else:
            pill = Text(" RX ", style=f"bold {background} on {self.colours['rx']}")
        self.query_one("#band", Static).update(band_line + pill)
        self.query_one("#tuning").set_class(info["ptt"], "transmitting")

        self.query_one("#sig", Static).update(f"{s_meter(info['sig'])}  {info['sig']:+d}DB")
        self.query_one("#sigbar", Static).update(signal_bar(info["sig"], self.colours))
        self.query_one("#bandplan", BandPlan).update_plan(info["segments"], freq)

        self.signal_history.append(info["sig"])
        self.draw_signal_history()

    def draw_signal_history(self):
        plot = self.query_one("#sigplot", PlotextPlot)
        plt = plot.plt
        plt.clear_data()
        plt.plot(list(self.signal_history), marker="braille", color=Color.parse(self.colours["plot"]).rgb)
        plt.xlim(0, SIGNAL_HISTORY_LENGTH)
        plt.ylim(-54, 60)
        plt.yticks([-54, -36, -18, 0, 20, 40, 60], ["S0", "S3", "S6", "S9", "+20", "+40", "+60"])
        plt.xticks([])
        plot.refresh()
