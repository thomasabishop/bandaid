import time
from contextlib import ExitStack

from band_segments import BAND_SEGMENTS
from get_band import get_band
from rig_controller import RigController
from ui.ui import BandaidUI


def app_info(freq, rig_state):
    band = get_band(freq)
    if band is None:
        return {**rig_state, "band_name": None, "band_hz_name": None, "segments": []}
    band_name, band_hz_name = band
    return {
        **rig_state,
        "band_name": band_name,
        "band_hz_name": band_hz_name,
        "segments": BAND_SEGMENTS.get(band_name, []),
    }


class App:
    def __init__(self, rig_controller, interval=1.0):
        self.rig_controller = rig_controller
        self.interval = interval

    def run(self):
        next_sec = time.monotonic()
        while True:
            state = self.rig_controller.get_state()
            yield app_info(state["freq"], state)
            next_sec += self.interval
            time.sleep(max(0, next_sec - time.monotonic()))


def main():
    with ExitStack() as stack:
        rig_controller = stack.enter_context(RigController())
        # sdr = stack.enter_context(Sdr())
        BandaidUI(App(rig_controller)).run()


if __name__ == "__main__":
    main()
