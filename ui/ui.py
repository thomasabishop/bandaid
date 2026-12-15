from collections import deque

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
    "graphite": {
        "background": "#131518",
        "foreground": "#d4d4d8",
        "dim": "#71717a",
        "border": "#2e3138",
        "title": "#5eead4",
        "freq": "#fbbf24",
        "rx": "#4ade80",
        "tx": "#f87171",
        "meter_high": "#fb923c",
        "marker": "#fbbf24",
        "plot": "#38bdf8",
        "segments": {
            "all_modes": "#a1a1aa",
            "beacon": "#facc15",
            "cw": "#60a5fa",
            "cw_mgm": "#818cf8",
            "data": "#a78bfa",
            "data_ssb": "#f472b6",
            "fm": "#34d399",
            "fm_repeater_input": "#2dd4bf",
            "fm_repeater_output": "#22d3ee",
            "fm_simplex": "#34d399",
            "narrowband": "#93c5fd",
            "satellite": "#e879f9",
            "ssb": "#fb923c",
        },
    },
    "campbell": {
        "background": "#0c0c0c",
        "foreground": "#cccccc",
        "dim": "#767676",
        "border": "#767676",
        "title": "#3b78ff",
        "freq": "#61d6d6",
        "rx": "#16c60c",
        "tx": "#e74856",
        "meter_high": "#c19c00",
        "marker": "#f9f1a5",
        "plot": "#3a96dd",
        "segments": {
            "all_modes": "#cccccc",
            "beacon": "#f9f1a5",
            "cw": "#3b78ff",
            "cw_mgm": "#3a96dd",
            "data": "#b4009e",
            "data_ssb": "#881798",
            "fm": "#16c60c",
            "fm_repeater_input": "#13a10e",
            "fm_repeater_output": "#61d6d6",
            "fm_simplex": "#16c60c",
            "narrowband": "#3a96dd",
            "satellite": "#c50f1f",
            "ssb": "#c19c00",
        },
    },
    "onedark": {
        "background": "#1b1e24",
        "foreground": "#c8ccd4",
        "dim": "#6b7280",
        "border": "#3a3f4b",
        "title": "#61afef",
        "freq": "#56d4f0",
        "rx": "#7ec16e",
        "tx": "#ef6b73",
        "meter_high": "#e5a550",
        "marker": "#f5d76e",
        "plot": "#c58af9",
        "segments": {
            "all_modes": "#abb2bf",
            "beacon": "#56b6c2",
            "cw": "#61afef",
            "cw_mgm": "#7aa2f7",
            "data": "#c678dd",
            "data_ssb": "#d19a66",
            "fm": "#98c379",
            "fm_repeater_input": "#7fc8a9",
            "fm_repeater_output": "#5fa88a",
            "fm_simplex": "#98c379",
            "narrowband": "#4db6ac",
            "satellite": "#f08fb5",
            "ssb": "#e5c07b",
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
        "tx": "#ff4433",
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
            "bandaid-rx": colours["rx"],
            "bandaid-tx": colours["tx"],
        },
    )

SIGNAL_HISTORY_LENGTH = 120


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
                detail.append(f"  {lo / 1e6:.3f} - {hi / 1e6:.3f} MHZ", style=colours["foreground"])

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
                label_line,
                ruler_line,
                Text("".join(marker), style=f"bold {colours['marker']}"),
                Text("".join(freqs), style=colours["dim"]),
            ]
        )


class BandaidUI(App):
    CSS_PATH = "ui.tcss"
    BINDINGS = [("q", "quit", "Quit"), ("t", "next_palette", "Palette")]

    def __init__(self, backend, palette="graphite"):
        super().__init__()
        self.backend = backend
        self.palette_name = palette
        self.colours = PALETTES[palette]
        self.signal_history = deque(maxlen=SIGNAL_HISTORY_LENGTH)
        self.last_info = None
        for name, colours in PALETTES.items():
            self.register_theme(make_theme(name, colours))
        self.theme = f"bandaid-{palette}"

    def compose(self) -> ComposeResult:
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
        if self.last_info:
            self.signal_history.pop()
            self.render_info(self.last_info)

    def render_info(self, info):
        self.last_info = info
        freq = info["freq"]
        mode = info["mode"][0]

        self.query_one("#freq", Digits).update(format_freq(freq))

        if info["band_name"]:
            band_text = f"{info['band_name'].upper()}  {info['band_hz_name'].upper()}  {mode}  "
        else:
            band_text = f"OUT OF BAND  {mode}  "
        background = self.colours["background"]
        if info["ptt"]:
            pill = Text(" TX ", style=f"bold {background} on {self.colours['tx']}")
        else:
            pill = Text(" RX ", style=f"bold {background} on {self.colours['rx']}")
        self.query_one("#band", Static).update(Text(band_text) + pill)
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
