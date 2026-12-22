import socket
import time


class RigTimeout(Exception):
    pass

class RigController:
    def __init__(self, host="localhost", port=4532, timeout=10.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.f = self.sock.makefile("rw", newline="\n")

    def _cmd(self, cmd, lines=1, attempts=3, delay=2):
        for attempt in range(1, attempts + 1):
            try:
                self.f.write(cmd + "\n")
                self.f.flush()
                raw = self.f.readline()
                if not raw:
                    raise ConnectionError("rigctld closed the connection")
                
                first_line = raw.strip()
               
                if first_line == "RPRT -5":
                    raise RigTimeout(f"rigtcltd command {cmd} timed out: {first_line}") 
               
                if first_line.startswith("RPRT -"):
                    raise RuntimeError(f"rigctld error: {first_line}")
                
                out = [first_line] + [self.f.readline().strip() for _ in range(lines -1)]
                return out
        
            except RigTimeout:
                if attempt == attempts:
                    raise
                print(f"rigctld command {cmd} timed out. Retry {attempt} of {attempts}")
                time.sleep(delay)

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
