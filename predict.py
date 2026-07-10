"""
predict.py

Reads the raw 2000 Hz, 4-channel (m1, m2, m3, grav) serial stream from
esp32_sensor.ino, applies the exact preprocessing chain from metadata.json,
and runs the TFLite ankle-angle model on each new window.

m1, m2, m3 (pins 32/33/34) are MyoWare-conditioned EMG channels and are
used as-is (no digital filtering). grav (pin 35) is the only channel that
gets the digital filter chain:
    raw (2000 Hz)
      -> EMA DC-blocker (alpha=0.002)
      -> 4th-order Butterworth bandpass 20-450 Hz (SOS, causal)
      -> rectify (abs)
      -> 4th-order Butterworth lowpass 6 Hz envelope (SOS, causal)

All 4 channels then go through:
      -> decimate 2000 Hz -> ~63.4635 Hz (fractional accumulator)
      -> causal EMA z-score normalization (seeded from metadata.json)
      -> sliding window of 75 samples x 4 channels
      -> TFLite inference -> angle_deg (already scaled by model graph)

Usage:
    python predict.py --port COM5 --model model.tflite --meta metadata.json
"""

import argparse
import json
import struct
import sys
import time
from collections import deque

import numpy as np
import serial

# ---------------- Frame format (must match esp32_sensor.ino) ----------------
SYNC_BYTE = 0xAA
FRAME_FMT = "<BIHHHHB"          # sync, seq, m1, m2, m3, grav, checksum
FRAME_SIZE = struct.calcsize(FRAME_FMT)  # 14 bytes


class SosCascade:
    """Causal cascaded biquad (SOS) filter with persistent per-channel state,
    Direct Form II Transposed. Equivalent to scipy.signal.sosfilt run
    sample-by-sample, avoiding per-call overhead so it can keep up with a
    live 2000 Hz stream."""

    def __init__(self, sos, n_channels):
        self.sos = np.asarray(sos, dtype=np.float64)
        self.n_sections = self.sos.shape[0]
        # state[ch, section] = [z1, z2]
        self.state = np.zeros((n_channels, self.n_sections, 2), dtype=np.float64)

    def process(self, ch, x):
        s = self.state[ch]
        for i in range(self.n_sections):
            b0, b1, b2, a0, a1, a2 = self.sos[i]
            z1, z2 = s[i, 0], s[i, 1]
            y = b0 * x + z1
            z1_new = b1 * x - a1 * y + z2
            z2_new = b2 * x - a2 * y
            s[i, 0] = z1_new
            s[i, 1] = z2_new
            x = y
        return x


class Preprocessor:
    def __init__(self, meta):
        chain = meta["grav_raw_filter_chain"]
        self.raw_fs = chain["raw_adc_rate_hz"]                 # 2000.0
        self.target_fs = meta["sample_rate_hz"]                # 63.4635
        self.decim_step = self.raw_fs / self.target_fs         # ~31.5028
        self.channels = meta["input_channels"]                 # [m1, m2, m3, grav_env]
        self.n_channels = len(self.channels)

        self.dc_alpha = chain["dc_removal"]["alpha"]
        self._dc_mean_grav = 0.0

        # Only 1 channel (grav) runs through these filters, so state is sized for 1.
        self.bp = SosCascade(chain["bandpass_filter"]["sos"], 1)
        self.lp = SosCascade(chain["envelope_lowpass_filter"]["sos"], 1)

        norm = meta["normalization"]
        self.norm_alpha = norm["alpha"]
        self.norm_eps = norm["eps"]
        # Seed with the trained running stats, in channel_order (matches input_channels)
        self.norm_mean = np.array(norm["EMA_mean"], dtype=np.float64)
        self.norm_var = np.array(norm["EMA_var"], dtype=np.float64)

        self.window_size = meta["window_size"]
        self.window = deque(maxlen=self.window_size)

        self._decim_acc = 0.0

        # Only the "grav" channel gets the bandpass/rectify/envelope chain.
        # m1/m2/m3 (the MyoWare-conditioned channels) are used as-is.
        self.grav_idx = self.channels.index("grav_env")

    def _dc_block(self, x):
        a = self.dc_alpha
        self._dc_mean_grav = (1 - a) * self._dc_mean_grav + a * x
        return x - self._dc_mean_grav

    def _normalize(self, x_vec):
        a = self.norm_alpha
        delta = x_vec - self.norm_mean
        self.norm_mean = self.norm_mean + a * delta
        self.norm_var = (1 - a) * (self.norm_var + a * delta * delta)
        return (x_vec - self.norm_mean) / np.sqrt(self.norm_var + self.norm_eps)

    def push_raw_sample(self, m1, m2, m3, grav):
        """Feed one raw sample (2000 Hz) for all 4 channels.
        Returns a completed (window_size, n_channels) float32 array when the
        window is full and a new decimated sample was just produced, else None.
        """
        raw = np.array([m1, m2, m3, grav], dtype=np.float64)

        # grav channel: DC-block -> bandpass -> rectify -> envelope lowpass
        g = self._dc_block(raw[self.grav_idx])
        g = self.bp.process(0, g)   # single active channel -> use slot 0
        g = abs(g)
        g = self.lp.process(0, g)

        env = raw.copy()
        env[self.grav_idx] = g
        # m1, m2, m3 pass through unfiltered (already conditioned on-board)
        self.last_grav_envelope = g  # exposed for external validation/debugging

        # fractional decimation: emit a feature sample every ~31.5 raw samples
        self._decim_acc += 1.0
        if self._decim_acc < self.decim_step:
            return None
        self._decim_acc -= self.decim_step

        feat = self._normalize(env)
        self.window.append(feat.astype(np.float32))

        if len(self.window) == self.window_size:
            return np.stack(self.window, axis=0)  # (window_size, n_channels)
        return None


class TFLiteModel:
    def __init__(self, model_path):
        Interpreter = None
        try:
            from tflite_runtime.interpreter import Interpreter
        except ImportError:
            try:
                from ai_edge_litert.interpreter import Interpreter
            except ImportError:
                from tensorflow.lite.python.interpreter import Interpreter
        self.interpreter = Interpreter(model_path=model_path)
        self.interpreter.allocate_tensors()
        self.input_details = self.interpreter.get_input_details()
        self.output_details = self.interpreter.get_output_details()

    def predict(self, window):
        x = window[np.newaxis, :, :].astype(np.float32)  # (1, window_size, n_channels)
        self.interpreter.set_tensor(self.input_details[0]["index"], x)
        self.interpreter.invoke()
        out = self.interpreter.get_tensor(self.output_details[0]["index"])
        return float(out[0, 0])


def read_frames(ser):
    """Generator yielding (m1, m2, m3, grav_raw) tuples, resyncing on the
    sync byte and validating checksum."""
    buf = bytearray()
    while True:
        buf += ser.read(max(1, ser.in_waiting))
        while True:
            idx = buf.find(bytes([SYNC_BYTE]))
            if idx == -1:
                buf.clear()
                break
            if len(buf) - idx < FRAME_SIZE:
                if idx > 0:
                    del buf[:idx]
                break
            chunk = bytes(buf[idx: idx + FRAME_SIZE])
            sync, seq, m1, m2, m3, grav, checksum = struct.unpack(FRAME_FMT, chunk)
            payload = chunk[1:13]  
            calc_chk = 0
            for b in payload:
                calc_chk ^= b
            del buf[:idx + FRAME_SIZE]
            if calc_chk != checksum:
                continue  # corrupt frame, skip
            yield m1, m2, m3, grav


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="COM3", help="Serial port, e.g. COM3 or /dev/ttyUSB0")
    ap.add_argument("--baud", type=int, default=921600)
    ap.add_argument("--model", default = "./model/model.tflite", help="Path to .tflite model")
    ap.add_argument("--meta", default="./model/metadata.json", help="Path to metadata.json")
    args = ap.parse_args()

    with open(args.meta) as f:
        meta = json.load(f)

    pre = Preprocessor(meta)
    model = TFLiteModel(args.model)

    horizon_ms = meta["prediction_horizon"]["actual_ms"]

    print(f"Connecting to {args.port} @ {args.baud} baud...")
    ser = serial.Serial(args.port, args.baud, timeout=1)
    time.sleep(2)  # allow ESP32 reset after opening port
    print("Streaming. Ctrl+C to stop.")

    try:
        for m1, m2, m3, grav_raw in read_frames(ser):
            window = pre.push_raw_sample(m1, m2, m3, grav_raw)
            if window is not None:
                angle = model.predict(window)
                ts = time.strftime("%H:%M:%S")
                print(f"[{ts}] predicted ankle angle: {angle:6.2f} deg "
                      f"(~{horizon_ms:.0f} ms ahead)")
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        ser.close()


if __name__ == "__main__":
    main()
