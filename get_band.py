def get_band(freq: int) -> tuple[str, str] | None:
    match freq:
        case _ if 7_000_000 <= freq <= 7_200_000:
            return ("40m", "7MHz")
        case _ if 10_100_000 <= freq <= 10_150_000:
            return ("30m", "10MHz")
        case _ if 14_000_000 <= freq <= 14_350_000:
            return ("20m", "14MHz")
        case _ if 18_068_000 <= freq <= 18_168_000:
            return ("17m", "18MHz")
        case _ if 21_000_000 <= freq <= 21_450_000:
            return ("15m", "21MHz")
        case _ if 24_890_000 <= freq <= 24_990_000:
            return ("12m", "24MHz")
        case _ if 28_000_000 <= freq <= 29_700_000:
            return ("10m", "28MHz")
        case _ if 50_000_000 <= freq <= 52_000_000:
            return ("6m", "50MHz")
        case _ if 144_000_000 <= freq <= 146_000_000:
            return ("2m", "144MHz")
        case _ if 430_000_000 <= freq <= 440_000_000:
            return ("70cm", "430MHz")
        case _:
            return None
