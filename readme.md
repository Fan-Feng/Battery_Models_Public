
# PV–BESS co-simulation with battery degradation in EnergyPlus

Code, models and scripts for the paper:

> Feng, F., Bayhan, B., Pang, Z., & Wang, Y. *An Integrated Evaluation Framework for Building Battery Energy Storage Performance and Long-Term Capacity Degradation.* Submitted to *Journal of Building Performance Simulation*. [DOI when available]

The framework runs multi-year EnergyPlus simulations of building PV–battery systems in which the battery capacity fades during the simulation. A new EMS actuator, added to the EnergyPlus source code, sets the maximum capacity of the battery, and a Python plugin updates it once per day from a calendar and cycle aging model driven by the simulated state of charge (SOC) and battery temperature. Because the capacity changes inside a single continuous run, the battery operation, the building loads and the capacity fade stay consistent over the whole analysis period.

## Contents

- [Repository structure](#repository-structure)
- [Requirements](#requirements)
- [1. Build the modified EnergyPlus](#1-build-the-modified-energyplus)
- [2. Run the simulations](#2-run-the-simulations)
- [3. Process the results](#3-process-the-results)
- [Degradation model](#degradation-model)
- [Case study](#case-study)
- [Notes](#notes)
- [Citation](#citation)
- [License](#license)
- [Acknowledgements](#acknowledgements)

## Repository structure

```
.
├── energyplus_patch/                 # changes to the EnergyPlus 24.2 source code
│   ├── ElectricPowerServiceManager.hh
│   └── ElectricPowerServiceManager.cc
├── models/
│   ├── PV25_BESS20/                  # one folder per PV–battery size
│   │   ├── *_V2420_exp.idf           # MSC control
│   │   ├── *_TOUCtrl_V2420_exp.idf   # TOU control
│   │   └── battery_cap_DegradationModel.py
│   ├── PV25_BESS40/
│   ├── PV50_BESS20/
│   └── PV50_BESS40/
├── weather/                          # place the Tampa TMY3 weather file here (not included)
├── scripts/
│   ├── convert_eso_runs.py           # EnergyPlus .eso -> compressed parquet
│   ├── mobamm_logs.py                # reads the daily degradation log in the .err files
│   ├── plot_soh_logs.py              # SOH figures with battery replacement
│   ├── plot_degradation_dashboard.py # one-year degradation dashboard + model checks
│   ├── dashboard_from_df.py          # same dashboard from a DataFrame in memory
│   └── lcca_all.py                   # 20-year life-cycle cost analysis and figures
└── results/                          # processed results (CSV) and figures of the paper
```

[Adjust this tree to match the repository.]

## Requirements

- EnergyPlus 24.2.0 source code and a C++ build toolchain (CMake, a C++17 compiler)
- Python 3.9+ for post-processing, with `numpy`, `pandas`, `pyarrow` and `matplotlib`
- The degradation plugin runs inside EnergyPlus through its Python plugin interface (PyEMS)

```bash
pip install numpy pandas pyarrow matplotlib
```

## 1. Build the modified EnergyPlus

The standard EnergyPlus distribution has no EMS actuator for the battery capacity. Two source files are modified (see Appendix A of the paper):

| File | Change |
|---|---|
| `src/EnergyPlus/ElectricPowerServiceManager.hh` | new member variables of `ElectricStorage`: override flags and values for the capacity and the degradation mechanism, and the capacity of the previous timestep |
| `src/EnergyPlus/ElectricPowerServiceManager.cc` | registration of the two actuators, resolution of the effective capacity and adjustment of the stored charge in the KiBaM calculation, and a new output variable |

After compiling, the EMS framework provides:

| Component type | Control type | Units |
|---|---|---|
| `Electrical Storage Battery` | `Maximum Module Capacity` | Ah |
| `Electrical Storage Battery` | `Degradation Mechanism` | – (1 = LAM, 2 = LLI, 3 = proportional) |

and the output variable `Electric Storage Battery Maximum Capacity` [Ah]. The capacity override is applied only after the warm-up period and only for positive values. The paper uses the proportional mechanism (3), which keeps the SOC unchanged when the capacity is reduced.

```bash
git clone --branch v24.2.0 https://github.com/NREL/EnergyPlus.git
cp energyplus_patch/ElectricPowerServiceManager.* EnergyPlus/src/EnergyPlus/
cd EnergyPlus && mkdir build && cd build
cmake .. -DCMAKE_BUILD_TYPE=Release
cmake --build . --config Release
```

## 2. Run the simulations

Download the TMY3 weather file for Tampa International Airport (`USA_FL_Tampa.Intl.AP.722110_TMY3.epw`) from the EnergyPlus weather data site and place it in `weather/`.

Each model folder contains the IDF files and a copy of the degradation plugin. Keep the plugin in the same folder as the IDF, or add its folder to `PythonPlugin:SearchPaths`. Then run, for example:

```bash
cd models/PV50_BESS40
energyplus -w ../../weather/USA_FL_Tampa.Intl.AP.722110_TMY3.epw -d . \
    USSFCZ2AWHhpslabIECC_2024_PV50_BESS40_TOUCtrl_V2420_exp.idf
```

The 21-year runs use a 10-min timestep; each takes about 2 h on a personal computer and writes an `.eso` file of about 550 MB. The plugin writes one line per simulated day to the `.err` file:

```
** Warning ** [MoBaMM] Day 365 | Q_cal=2.2822% | Q_cyc=0.8297% | C_eff=9.6888 Ah rainflow_count=[(range, mean, count), ...]
```

## 3. Process the results

Run the scripts from the folder that contains the model folders.

```bash
# convert the .eso files to compressed parquet (results_parquet/<case>.parquet)
python convert_eso_runs.py                    # all finished runs
python convert_eso_runs.py PV50_BESS40_TOU    # one case
python convert_eso_runs.py --wait             # wait for running simulations, convert each when it finishes

# SOH over 20 years with battery replacement (from the .err logs, no conversion needed)
python plot_soh_logs.py .

# one-year degradation dashboard of a case, with model checks
python plot_degradation_dashboard.py results_parquet/PV50_BESS40_TOU.parquet 1

# 20-year life-cycle cost analysis
python lcca_all.py results_parquet            # exact: year-by-year bills from the converted runs
python lcca_all.py --logs .                   # estimate from the .err logs
```

| Script | Outputs | Paper |
|---|---|---|
| `plot_soh_logs.py` | `capacity_replacement_PV25.png`, `capacity_replacement_PV50.png` | SOH figure |
| `plot_degradation_dashboard.py` | `dashboard_<case>_year<N>.png`, `dashboard_checks_<case>_year<N>.txt` | detailed check of PV50-B40-TOU |
| `lcca_all.py` | `lcca_results.csv`, `lcca_sensitivity.csv`, `lcca_annual_savings.csv`, `Fig_Lifecycle_NPV.png`, `Fig_Lifecycle_CashFlow.png`, `Fig_Lifecycle_Sensitivity.png` | life-cycle cost table and figures |

The dashboard script recomputes the daily capacity loss from the simulated SOC and temperature with the same model and compares it with the capacity reported by EnergyPlus; it also checks that the rainflow cycles equal half the SOC throughput.

## Degradation model

The plugin (`battery_cap_DegradationModel.py`) reads the battery SOC and the air temperature of the zone that contains the battery (`BATTERY_ZONE`, the garage in the case study) at every timestep. At the first timestep of hour 23 of each day, it computes

- **Calendar aging:** $Q_\mathrm{cal}(t) = \bar{k}_\mathrm{cal}\sqrt{t}$, with $k_\mathrm{cal} = A_\mathrm{cal}\exp(-E_a/RT)\exp(\alpha_\mathrm{SOC}\overline{\mathrm{SOC}})$ evaluated daily and averaged over the days simulated so far;
- **Cycle aging:** rainflow counting of the day's SOC (ASTM E1049), with $\Delta Q_\mathrm{cyc} = \sum_i n_i\,\Delta\mathrm{DOD}_i / (2N_f)$ and $N_f = A_\mathrm{cyc}\,\Delta\mathrm{DOD}^{-\beta}\exp(E_{a,\mathrm{cyc}}/RT)$; cycles shallower than $\Delta\mathrm{DOD}_\mathrm{min}$ are ignored;
- **Capacity:** $C = C_0\max(1 - Q_\mathrm{cal} - Q_\mathrm{cyc},\ 0.8)$, written to the `Maximum Module Capacity` actuator.

$T$ is the daily mean battery temperature. Parameter values used in the paper (see Section 2.4 of the paper for their sources):

| Parameter | Value | Unit |
|---|---|---|
| $A_\mathrm{cal}$ | 64.2 | day$^{-1/2}$ |
| $E_a$ | 28,440 | J/mol |
| $\alpha_\mathrm{SOC}$ | 0.9 | – |
| $A_\mathrm{cyc}$ | 0.3 | – |
| $\beta$ | 1.4 | – |
| $E_{a,\mathrm{cyc}}$ | 24,500 | J/mol |
| $\Delta\mathrm{DOD}_\mathrm{min}$ | 0.02 | – |
| $C_0$ | 10 | Ah per module |
| End of life | 0.80 | SOH |

With these values, about 4,000 cycles at 80% depth of discharge and 25 °C reduce the capacity to 80%. Any other model that predicts the capacity can replace this one without changing EnergyPlus.

## Case study

Single-family detached house (PNNL residential prototype, 2024 IECC, climate zone 2A, air-source heat pump, slab-on-grade) in Tampa, Florida; EnergyPlus 24.2, 10-min timestep, TMY3 weather.

| Case | PV (DC rating) | Battery (modules, parallel × series) | Control |
|---|---|---|---|
| Baseline | – | – | – |
| PV25, PV50 | 2.24 kW, 4.28 kW | – | – |
| PVxx-B20-MSC / -TOU | 2.24 or 4.28 kW | 21 × 4 × 10 Ah (≈10 kWh) | maximize self-consumption / TOU schedule |
| PVxx-B40-MSC / -TOU | 2.24 or 4.28 kW | 42 × 4 × 10 Ah (≈20 kWh) | maximize self-consumption / TOU schedule |

- **MSC:** built-in storage scheme `TrackFacilityElectricDemandStoreExcessOnSite`.
- **TOU:** PyEMS sets the `Power Charge Rate` and `Power Draw Rate` actuators of the load center from seasonal schedules (2.5 kW design charge and discharge power).
- **Tariff used in the analysis:** summer (June–September) weekday on-peak 12:00–21:00 at $0.35/kWh; winter weekday on-peak 6:00–10:00 and 18:00–22:00 at $0.25/kWh; off-peak $0.15/kWh, including weekends and holidays; export $0.05/kWh.

## Notes

- The plugin identifies the run period by its environment number (3 in the provided models); check it if the IDF has a different number of sizing periods.
- After the end of life, EnergyPlus holds the capacity at 80%; battery replacement is applied in post-processing (`plot_soh_logs.py`, `lcca_all.py`).
- The battery temperature is the air temperature of the zone that contains the battery; heat generated by the battery and thermal management are not modeled.
- The degradation model represents capacity fade only; the increase in internal resistance is not modeled.
- The `.eso` files are not included because of their size; the processed results in `results/` reproduce the figures and tables of the paper.

## Citation

If you use this code, please cite:

```bibtex
@article{Feng2026BESS,
  author  = {Feng, Fan and Bayhan, Burhan and Pang, Zhihong and Wang, Ying},
  title   = {An Integrated Evaluation Framework for Building Battery Energy Storage Performance and Long-Term Capacity Degradation},
  journal = {Journal of Building Performance Simulation},
  year    = {[year]},
  note    = {Under review},
  doi     = {[DOI]}
}
```

## License

The modified EnergyPlus source files are distributed under the EnergyPlus license (see the EnergyPlus repository). The other code in this repository is released under [license, e.g. BSD-3-Clause].

## Acknowledgements

This work was supported by Louisiana State University through the 2025 Provost's Fund for Innovation in Research Awards.

## Contact

Fan Feng — ffeng2@lsu.edu, Bert S. Turner Department of Construction Management, Louisiana State University
