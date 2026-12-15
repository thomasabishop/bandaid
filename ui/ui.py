from collections import deque

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.theme import Theme
from textual.widgets import Digits, Static
from textual.worker import get_current_worker
from textual_plotext import PlotextPlot

PHOSPHOR = "#33ff66"
PHOSPHOR_DIM = "#1a7a33"
WARNING = "#ff4433"
BLACK = "#000000"

NOSTROMO = Theme(
    name="nostromo",
    primary=PHOSPHOR,
    secondary=PHOSPHOR_DIM,
    accent=PHOSPHOR,
    foreground=PHOSPHOR,
    background=BLACK,
    surface=BLACK,
    panel=BLACK,
    error=WARNING,
    dark=True,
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


def signal_bar(db):
    # One cell per S-unit up to S9, then one per 10 dB over S9.
    cells = ["▮" if db >= (unit - 9) * 6 else "▯" for unit in range(1, 10)]
    cells += ["▮" if db >= over else "▯" for over in range(10, 70, 10)]
    return Text("".join(cells[:9]), style=PHOSPHOR) + Text("".join(cells[9:]), style=WARNING)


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
        if not self.segments:
            return Text("NO BAND PLAN", style=PHOSPHOR_DIM, justify="center")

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

        labels = [" "] * line_width
        ruler = ["━"] * line_width
        marker = [" "] * line_width
        freqs = [" "] * line_width
        current_label = None
        detail = Text("OUTSIDE BAND PLAN", style=PHOSPHOR_DIM)

        for index, (name, lo, hi) in enumerate(ranges):
            start = starts[index]
            end = starts[index + 1]
            ruler[start] = "┃"
            ruler[end] = "┃"
            label = short_label(name)
            offset = start + (end - start - len(label) + 1) // 2
            label_fits = len(label) <= end - start - 1
            if label_fits:
                labels[offset : offset + len(label)] = label
            if self.freq is not None and lo <= self.freq < hi:
                marker[start + round((self.freq - lo) / (hi - lo) * (end - start))] = "▲"
                detail = Text(f" {full_label(name)} ", style=f"reverse bold {PHOSPHOR}")
                detail += Text(f"  {lo / 1e6:.3f} - {hi / 1e6:.3f} MHZ", style=PHOSPHOR)
                if label_fits:
                    current_label = (offset, offset + len(label))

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

        label_line = Text("".join(labels))
        if current_label:
            label_line.stylize(f"reverse bold {PHOSPHOR}", *current_label)

        detail = Text(" " * max(0, line_width - len(detail))) + detail

        return Text("\n").join(
            [
                detail,
                label_line,
                Text("".join(ruler)),
                Text("".join(marker), style=f"bold {PHOSPHOR}"),
                Text("".join(freqs), style=PHOSPHOR_DIM),
            ]
        )


class BandaidUI(App):
    CSS_PATH = "ui.tcss"
    BINDINGS = [("q", "quit", "Quit")]

    def __init__(self, backend):
        super().__init__()
        self.backend = backend
        self.signal_history = deque(maxlen=SIGNAL_HISTORY_LENGTH)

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
        self.register_theme(NOSTROMO)
        self.theme = "nostromo"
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

    def render_info(self, info):
        freq = info["freq"]
        mode = info["mode"][0]

        self.query_one("#freq", Digits).update(format_freq(freq))

        if info["band_name"]:
            band_text = f"{info['band_name'].upper()}  {info['band_hz_name'].upper()}  {mode}  "
        else:
            band_text = f"OUT OF BAND  {mode}  "
        if info["ptt"]:
            pill = Text(" TX ", style=f"bold {BLACK} on {WARNING}")
        else:
            pill = Text(" RX ", style=f"bold {BLACK} on {PHOSPHOR}")
        self.query_one("#band", Static).update(Text(band_text) + pill)
        self.query_one("#tuning").set_class(info["ptt"], "transmitting")

        self.query_one("#sig", Static).update(f"{s_meter(info['sig'])}  {info['sig']:+d}DB")
        self.query_one("#sigbar", Static).update(signal_bar(info["sig"]))
        self.query_one("#bandplan", BandPlan).update_plan(info["segments"], freq)

        self.signal_history.append(info["sig"])
        self.draw_signal_history()

    def draw_signal_history(self):
        plot = self.query_one("#sigplot", PlotextPlot)
        plt = plot.plt
        plt.clear_data()
        plt.plot(list(self.signal_history), marker="braille", color=(51, 255, 102))
        plt.xlim(0, SIGNAL_HISTORY_LENGTH)
        plt.ylim(-54, 60)
        plt.yticks([-54, -36, -18, 0, 20, 40, 60], ["S0", "S3", "S6", "S9", "+20", "+40", "+60"])
        plt.xticks([])
        plot.refresh()
