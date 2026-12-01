"""
EnergyPlus ESO → CSV Converter
===============================
Reads a .eso output file, parses it into a pandas DataFrame,
and saves it as a .csv file.

Usage:
    python eso_to_csv.py input.eso output.csv
Or edit ESO_PATH / CSV_PATH below and run directly.
"""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import matplotlib.ticker as mticker



def eso2csv(ESO_PATH=ESO_PATH, CSV_PATH=CSV_PATH, SKIP_DESIGN_DAYS=SKIP_DESIGN_DAYS):
    # ══════════════════════════════════════════════════════════════
    # STEP 1 — Parse Data Dictionary
    # Maps variable_id (int) → human-readable column name
    # ════════════════════════════════════
    var_map = {}

    print("Reading data dictionary...")
    with open(ESO_PATH, "r") as f:
        for line in f:
            line = line.strip()
            if line == "End of Data Dictionary":
                break
            parts = line.split(",")
            if len(parts) < 3:
                continue
            try:
                var_id = int(parts[0])
            except ValueError:
                continue
            if var_id <= 6:   # skip special time-record IDs
                continue
            obj_name = parts[2].strip()
            var_name = parts[3].strip().split("!")[0].strip() if len(parts) > 3 else ""
            col_name = f"{obj_name}:{var_name}" if obj_name else var_name
            var_map[var_id] = col_name

    print(f"Found {len(var_map)} variables:")
    #for vid, name in var_map.items():
    #    print(f"  [{vid}] {name}")


    # ══════════════════════════════════════════════════════════════
    # STEP 2 — Parse Data Section into list of dicts
    # ══════════════════════════════════════════════════════════════
    records  = []
    current  = {}
    in_data  = False

    print("\nParsing data...")
    with open(ESO_PATH, "r") as f:
        for line in f:
            line = line.strip()

            if line == "End of Data Dictionary":
                in_data = True
                continue
            if not in_data:
                continue
            if line == "End of Data":
                if current:
                    records.append(current)
                break

            parts = line.split(",")
            if not parts:
                continue

            try:
                record_id = int(parts[0])
            except ValueError:
                continue

            # ── Timestep record (id=2) ────────────────────────────
            if record_id == 2 and len(parts) >= 9:
                if current:
                    records.append(current)
                current = {}

                try:
                    month   = int(parts[2])
                    day     = int(parts[3])
                    hour    = int(parts[5])
                    end_min = float(parts[7])
                    daytype = parts[8].strip()
                except (ValueError, IndexError):
                    current = {}
                    continue

                if SKIP_DESIGN_DAYS and "DesignDay" in daytype:
                    current = {}
                    continue

                # Convert EnergyPlus time to datetime
                total_min = int((hour - 1) * 60 + end_min)
                h = total_min // 60
                m = total_min % 60
                if h == 24:
                    h = 0
                current["DateTime"] = f"2024-{month:02d}-{day:02d} {h:02d}:{m:02d}:00"

            # ── Data value record ─────────────────────────────────
            elif record_id in var_map and current:
                try:
                    current[var_map[record_id]] = float(parts[1])
                except (ValueError, IndexError):
                    current[var_map[record_id]] = None


    # ══════════════════════════════════════════════════════════════
    # STEP 3 — Build DataFrame
    # ══════════════════════════════════════════════════════════════
    if not records:
        print("No data records found — check ESO file or design day filter.")
        sys.exit(1)

    df = pd.DataFrame(records)

    # Set DateTime as index with proper dtype
    df["DateTime"] = pd.to_datetime(df["DateTime"])
    df = df.set_index("DateTime")

    # Reorder columns to match var_map order
    cols_ordered = [c for c in var_map.values() if c in df.columns]
    df = df[cols_ordered]

    #print(f"\nDataFrame shape: {df.shape}")
    #print(f"Date range: {df.index[0]}  →  {df.index[-1]}")
    #print(f"\nColumns:")
    #for c in df.columns:
    #    print(f"  {c}")
    #print(f"\nSample (first 3 rows):")
    #print(df.head(3).to_string())


    # ══════════════════════════════════════════════════════════════
    # STEP 4 — Save to CSV
    # ══════════════════════════════════════════════════════════════

    idx = pd.date_range("2010-01-01 00:10:00", "2031-01-01 00:00:00", freq="10min")
    idx = idx[~((idx.month == 2) & (idx.day == 29))]

    df.index = idx

    #df.to_csv(CSV_PATH)
    #print(f"\nSaved → {CSV_PATH}")
    return df


ESO_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV25_BESS20\USSFCZ2AWHhpslabIECC_2024_PV25_BESS20_TOUCtrl_V2420_expout.eso"   # ← change if needed
CSV_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV25_BESS20\USSFCZ2AWHhpslabIECC_2024_PV25_BESS20_TOUCtrl_V2420_expout.csv"
SKIP_DESIGN_DAYS = True   # set False to include design days
df_PV25_BESS20_TOU = eso2csv(ESO_PATH, CSV_PATH, SKIP_DESIGN_DAYS)


ESO_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV25_BESS20\USSFCZ2AWHhpslabIECC_2024_PV25_BESS20_V2420_expout.eso"   # ← change if needed
CSV_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV25_BESS20\USSFCZ2AWHhpslabIECC_2024_PV25_BESS20_V2420_expoutt.csv"
SKIP_DESIGN_DAYS = True   # set False to include design days
df_PV25_BESS20_bsl = eso2csv(ESO_PATH, CSV_PATH, SKIP_DESIGN_DAYS)

ESO_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV25_BESS40\USSFCZ2AWHhpslabIECC_2024_PV25_BESS40_TOUCtrl_V2420_expout.eso"   # ← change if needed
CSV_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV25_BESS40\USSFCZ2AWHhpslabIECC_2024_PV25_BESS40_TOUCtrl_V2420_expout.csv"
SKIP_DESIGN_DAYS = True   # set False to include design days
df_PV25_BESS40_TOU = eso2csv(ESO_PATH, CSV_PATH, SKIP_DESIGN_DAYS)



ESO_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV25_BESS40\USSFCZ2AWHhpslabIECC_2024_PV25_BESS40_V2420_expout.eso"   # ← change if needed
CSV_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV25_BESS40\USSFCZ2AWHhpslabIECC_2024_PV25_BESS40_V2420_expoutt.csv"
SKIP_DESIGN_DAYS = True   # set False to include design days
df_PV25_BESS40_bsl = eso2csv(ESO_PATH, CSV_PATH, SKIP_DESIGN_DAYS)

ESO_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV50_BESS20\USSFCZ2AWHhpslabIECC_2024_PV50_BESS20_TOUCtrl_V2420_expout.eso"   # ← change if needed
CSV_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV50_BESS20\USSFCZ2AWHhpslabIECC_2024_PV50_BESS20_TOUCtrl_V2420_expout.csv"
SKIP_DESIGN_DAYS = True   # set False to include design days
df_PV50_BESS20_TOU = eso2csv(ESO_PATH, CSV_PATH, SKIP_DESIGN_DAYS)


ESO_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV50_BESS20\USSFCZ2AWHhpslabIECC_2024_PV50_BESS20_V2420_expout.eso"   # ← change if needed
CSV_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV50_BESS20\USSFCZ2AWHhpslabIECC_2024_PV50_BESS20_V2420_expoutt.csv"
SKIP_DESIGN_DAYS = True   # set False to include design days
df_PV50_BESS20_bsl = eso2csv(ESO_PATH, CSV_PATH, SKIP_DESIGN_DAYS)

ESO_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV50_BESS40\USSFCZ2AWHhpslabIECC_2024_PV50_BESS40_TOUCtrl_V2420_expout.eso"   # ← change if needed
CSV_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV50_BESS40\USSFCZ2AWHhpslabIECC_2024_PV50_BESS40_TOUCtrl_V2420_expout.csv"
SKIP_DESIGN_DAYS = True   # set False to include design days
df_PV50_BESS40_TOU = eso2csv(ESO_PATH, CSV_PATH, SKIP_DESIGN_DAYS)



ESO_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV50_BESS40\USSFCZ2AWHhpslabIECC_2024_PV50_BESS40_V2420_expout.eso"   # ← change if needed
CSV_PATH = r".\Models\2_DegradationModels_KiBaM\v2420\PV50_BESS40\USSFCZ2AWHhpslabIECC_2024_PV50_BESS40_V2420_expoutt.csv"
SKIP_DESIGN_DAYS = True   # set False to include design days
df_PV50_BESS40_bsl = eso2csv(ESO_PATH, CSV_PATH, SKIP_DESIGN_DAYS)
