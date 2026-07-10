"""
validate_model.py

Runs the exact same Preprocessor from predict.py over the real logged
raw EMG data (live_train_*_emg_raw.csv), builds 75x4 windows, aligns
each window to the nearest angle_deg label (from live_train_*.csv) by
timestamp, runs the TFLite model, and reports error metrics.
"""

import json
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from predict import Preprocessor, TFLiteModel

RAW_CSV = "./logs/live_train_20260708_160205_emg_raw.csv"
LABEL_CSV = "./logs/live_train_20260708_160205.csv"
MODEL_PATH = "./model/model.tflite"
META_PATH = "./model/metadata.json"

with open(META_PATH) as f:
    meta = json.load(f)

print("Loading raw data...")
raw = pd.read_csv(RAW_CSV)
lab = pd.read_csv(LABEL_CSV)
print(f"raw rows: {len(raw)}, label rows: {len(lab)}")

pre = Preprocessor(meta)
model = TFLiteModel(MODEL_PATH)

m1 = raw["m1"].to_numpy()
m2 = raw["m2"].to_numpy()
m3 = raw["m3"].to_numpy()
grav = raw["grav_raw"].to_numpy()
t_mono = raw["t_mono"].to_numpy()
raw_grav_env = raw["grav_env"].to_numpy()  # logged envelope, for sanity check only

window_end_times = []
window_list = []
my_grav_env_trace = np.empty(len(raw), dtype=np.float64)

print("Running preprocessing pipeline over raw data...")
t0 = time.time()
for i in range(len(raw)):
    w = pre.push_raw_sample(int(m1[i]), int(m2[i]), int(m3[i]), int(grav[i]))
    my_grav_env_trace[i] = pre.last_grav_envelope
    if w is not None:
        window_end_times.append(t_mono[i])
        window_list.append(w)
print(f"done in {time.time()-t0:.1f}s, produced {len(window_list)} windows")

# ---- sanity check: my computed grav envelope vs the one logged in the CSV ----
# (user flagged that the on-device filter used when logging may differ from
# metadata.json's grav_raw_filter_chain, so mismatch here is expected/informative,
# not necessarily a bug)
valid = raw_grav_env > 0
if valid.any():
    diff = my_grav_env_trace[valid] - raw_grav_env[valid]
    corr_env = np.corrcoef(my_grav_env_trace[valid], raw_grav_env[valid])[0, 1]
    print(f"\n[grav_env check] correlation with logged grav_env: {corr_env:.4f}")
    print(f"[grav_env check] mean abs diff: {np.abs(diff).mean():.4f}, "
          f"logged mean: {raw_grav_env[valid].mean():.4f}, "
          f"mine mean: {my_grav_env_trace[valid].mean():.4f}")

# ---- align windows to labels ----
win_df = pd.DataFrame({"t_mono": window_end_times, "widx": range(len(window_list))})
win_df = win_df.sort_values("t_mono")
lab_sorted = lab.sort_values("t_mono")

merged = pd.merge_asof(
    lab_sorted, win_df, on="t_mono", direction="backward", tolerance=0.2
)
matched = merged.dropna(subset=["widx"])
print(f"\nlabel rows: {len(lab)}, matched to a window (within 200ms): {len(matched)}")

print("Running TFLite inference on matched windows...")
preds = []
for widx in matched["widx"].astype(int):
    window = window_list[widx]
    preds.append(model.predict(window))
matched = matched.copy()
matched["pred_deg"] = preds
matched["error"] = matched["pred_deg"] - matched["angle_deg"]

mae = matched["error"].abs().mean()
rmse = np.sqrt((matched["error"] ** 2).mean())
corr = matched["pred_deg"].corr(matched["angle_deg"])
bias = matched["error"].mean()

print("\n=== Validation results ===")
print(f"matched samples: {len(matched)}")
print(f"MAE:  {mae:.3f} deg")  
print(f"RMSE: {rmse:.3f} deg")
print(f"bias (mean error): {bias:.3f} deg")
print(f"correlation (pred vs true): {corr:.4f}")
print(f"true angle range: [{matched['angle_deg'].min():.2f}, {matched['angle_deg'].max():.2f}]")
print(f"pred angle range: [{matched['pred_deg'].min():.2f}, {matched['pred_deg'].max():.2f}]")

