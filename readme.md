
# PV–BESS co-simulation with battery degradation in EnergyPlus

Code, models and scripts for the paper:

> Feng, F., Bayhan, B., Pang, Z., & Wang, Y. *An Integrated Evaluation Framework for Building Battery Energy Storage Performance and Long-Term Capacity Degradation.* Submitted to *Journal of Building Performance Simulation*.

The framework runs multi-year EnergyPlus simulations of building PV–battery systems in which the battery capacity fades during the simulation. A new EMS actuator, added to the EnergyPlus source code, sets the maximum capacity of the battery, and a Python plugin updates it once per day from a calendar and cycle aging model driven by the simulated state of charge (SOC) and battery temperature. Because the capacity changes inside a single continuous run, the battery operation, the building loads and the capacity fade stay consistent over the whole analysis period.

## Contents

- [Repository structure](#repository-structure)
- [Requirements](#requirements)
- [1. Build the modified EnergyPlus](#1-build-the-modified-energyplus)
- [2. Run the simulations](#2-run-the-simulations)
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
│   ├── One_year_sim/                 # one folder contains 11 one-year simulations
│   └── 21_year_sim/                  # one folder contains 8 21-year simulations
├── weather/                          # Contains the Tampa TMY3 weather file here 
├── scripts/
│   ├── convert_eso_runs.py           # EnergyPlus .eso -> compressed parquet
│   └── One_yr_result_anlaysis.py     # reads and analyze one year simulation results. 
└── Figures/                          # figures of the paper
```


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

The modified EnergyPlus source files are distributed under the EnergyPlus license (see the EnergyPlus repository). The other code in this repository is released under [BSD-3-Clause].

## Acknowledgements

This work was supported by Louisiana State University through the 2025 Provost's Fund for Innovation in Research Awards.

## Contact

Fan Feng — ffeng2@lsu.edu, Bert S. Turner Department of Construction Management, Louisiana State University
