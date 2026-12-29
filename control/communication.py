"""12-byte chassis protocol and fail-closed receiver. No port opens on import."""
from binascii import crc_hqx
from math import isfinite
from struct import Struct
from time import monotonic

DATA = Struct("<2sBBhhh")  # magic, version, sequence, mm/s, mm/s, mrad/s
CRC = Struct("<H")
MAGIC = b"CV"
SIZE = DATA.size + CRC.size
STOP = (0., 0., 0.)


def mock_send(vx, vy, wz):
    """Return the command a simulated chassis would receive."""
    if not all(isfinite(v) for v in (vx, vy, wz)):
        raise ValueError("Non-finite velocity")
    return {"vx": vx, "vy": vy, "wz": wz}


def encode(seq, vx, vy, wz):
    """Quantize SI speeds, rejecting invalid/out-of-envelope commands."""
    if not (abs(vx) <= 1.5 and abs(vy) <= 1.5 and abs(wz) <= 6):
        raise ValueError("Velocity outside protocol limits")
    raw = DATA.pack(MAGIC, 1, seq % 256, *(round(v * 1000) for v in (vx, vy, wz)))
    return raw + CRC.pack(crc_hqx(raw, 0xffff))


def decode(frame):
    if len(frame) != SIZE:
        raise ValueError("Invalid frame size")
    magic, version, seq, x, y, w = DATA.unpack_from(frame)
    speeds = (x / 1000, y / 1000, w / 1000)
    if magic != MAGIC or version != 1 or frame != encode(seq, *speeds):
        raise ValueError("Invalid command frame")
    return seq, speeds


class Receiver:
    """Stream decoder for STM32 emulation, including split packets and stale data."""
    def __init__(self, timeout=0.2):
        self.timeout = timeout
        self.buffer = bytearray()
        self.last = float("-inf")
        self.seq = None
        self.velocity = STOP

    def feed(self, data, now=None):
        now = monotonic() if now is None else now
        self.buffer.extend(data)
        while len(self.buffer) >= SIZE:
            start = self.buffer.find(MAGIC)
            if start == -1:
                del self.buffer[:-1]
                break
            del self.buffer[:start]
            if len(self.buffer) < SIZE:
                break
            try:
                seq, velocity = decode(self.buffer[:SIZE])
            except ValueError:
                del self.buffer[:1]
                self.velocity = STOP
                continue
            del self.buffer[:SIZE]
            if (self.seq is None or now - self.last >= self.timeout
                    or 0 < (seq - self.seq) % 256 < 128):
                self.seq, self.last, self.velocity = seq, now, velocity
        return self.read(now)

    def read(self, now=None):
        now = monotonic() if now is None else now
        return self.velocity if 0 <= now - self.last < self.timeout else STOP


def send(port, seq, velocity):
    """Accept an already configured binary stream, including a serial port."""
    packet = encode(seq, *velocity)
    if port.write(packet) != len(packet):
        raise IOError("Incomplete chassis write")
