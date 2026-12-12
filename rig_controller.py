import socket


class RigController:
    def __init__(self, host="localhost", port=4532, timeout=2.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.f = self.sock.makefile("rw", newline="\n")

    def _cmd(self, cmd, lines=1):
        self.f.write(cmd + "\n")
        self.f.flush()
        out = [self.f.readline().strip() for _ in range(lines)]
        if out[0].startswith("RPRT") and out[0] != "RPRT 0":
            raise RuntimeError(f"rigctld error: {out[0]}")
        return out

    def get_freq(self):
        return int(self._cmd("f")[0])

    def get_mode(self):
        mode, passband = self._cmd("m", 2)
        return mode, int(passband)

    def get_ptt(self):
        return self._cmd("t")[0] == "1"

    def get_strength(self):
        return int(self._cmd("l STRENGTH")[0])

    def get_state(self):
        return {
            "freq": self.get_freq(),
            "mode": self.get_mode(),
            "ptt": self.get_ptt(),
            "sig": self.get_strength(),
        }

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.f.close()
        self.sock.close()
