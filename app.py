import time
from contextlib import ExitStack

from band_classifications import BAND_CLASSIFICATIONS
from get_band import get_band
from rig_controller import RigController


def band_info(freq, rig_state):
    band = get_band(freq)
    if band is None:
        return {**rig_state, "band": None, "label": None, "segments": []}
    name, label = band
    return {
        **rig_state,
        "band": name,
        "label": label,
        "segments": BAND_CLASSIFICATIONS.get(name, []),
    }


class App:
    def __init__(self, rig_controller, band_info_factory, ui=None, interval=1.0):
        self.rig_controller = rig_controller
        self.band_info_factory = (band_info_factory,)
        self.ui = ui
        self.interval = interval

    def run(self):
        while True:
            # self.ui.render(self.band_factory.build(freq))
            state = self.rig_controller.get_state()
            yield state, band_info(state.freq, state)
            time.sleep(self.interval)


def main():
    with ExitStack() as stack:
        rig_controller = stack.enter_context(RigController())
        # sdr = stack.enter_context(Sdr())
        App(rig_controller.BandInfoFactory()).run()


if __name__ == "__main__":
    main()
