import time
from contextlib import ExitStack

from band_segments import BAND_SEGMENTS
from get_band import get_band
from rig_controller import RigController


def app_info(freq, rig_state):
    band = get_band(freq)
    if band is None:
        return {**rig_state, "band": None, "label": None, "segments": []}
    band_name, band_hz_name = band
    return {
        **rig_state,
        "band_name": band_name,
        "label": band_hz_name,
        "segments": BAND_SEGMENTS.get(band_name, []),
    }


class App:
    def __init__(self, rig_controller, ui=None, interval=1.0):
        self.rig_controller = rig_controller
        self.ui = ui
        self.interval = interval

    def run(self):
        next_sec = time.monotonic()
        while True:
            state = self.rig_controller.get_state()
            # self.ui.render(self.band_factory.build(freq))
            yield app_info(state["freq"], state)
            next_sec += self.interval
            time.sleep(max(0, next_sec - time.monotonic()))


def main():
    with ExitStack() as stack:
        rig_controller = stack.enter_context(RigController())
        # sdr = stack.enter_context(Sdr())
        # App(rig_controller).run()
        for info in App(rig_controller).run():
            print(info)


if __name__ == "__main__":
    main()
