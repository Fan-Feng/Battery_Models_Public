"""
MoBaMM Battery Degradation Plugin for EnergyPlus
=================================================
v2: rainflow_count fixed (flat SOC peaks/valleys were not counted as cycles).
Model: Naumann et al. (2018) + Schimpe et al. (2018)
Chemistry: LiFePO4 (LFP)
Degradation: Calendar aging + Cycle aging (Rainflow counting)

Usage:
  - Place this file in your EnergyPlus simulation directory
  - Add PythonPlugin:Instance to your IDF referencing this file
  - Set battery name to match your IDF (default: "BatterySimple")
"""

import math
from pyenergyplus.plugin import EnergyPlusPlugin


# ══════════════════════════════════════════════════════════════
# RAINFLOW COUNTING  (pure Python, ASTM E1049)
# ══════════════════════════════════════════════════════════════
def rainflow_count(series, tol=1e-9):
    """
    Rainflow cycle counting — ASTM E1049 three-point method.
    Returns list of (range, mean, count) tuples.
    series : list of float values (SOC history)

    FIX (v2): plateaus (equal consecutive SOC values, e.g. the SOC held at its limit or
    between scheduled charge/discharge periods) are collapsed before the turning points
    are found; before, a flat peak or valley was never detected and the cycle was lost.
    A half cycle that contains the starting point now removes that starting point.
    """
    # Collapse plateaus
    s = [series[0]]
    for v in series[1:]:
        if abs(v - s[-1]) > tol:
            s.append(v)
    if len(s) < 2:
        return []

    # Extract turning points
    pts = [s[0]]
    for i in range(1, len(s) - 1):
        if (s[i] - s[i-1]) * (s[i+1] - s[i]) < 0:
            pts.append(s[i])
    pts.append(s[-1])

    cycles = []
    stack  = []

    for pt in pts:
        stack.append(pt)
        while len(stack) >= 3:
            X = abs(stack[-1] - stack[-2])
            Y = abs(stack[-2] - stack[-3])
            if X < Y:
                break
            mean = (stack[-2] + stack[-3]) / 2
            if len(stack) == 3:              # Y contains the starting point: half cycle
                cycles.append((Y, mean, 0.5))
                stack.pop(0)
            else:                            # full cycle: remove both points of Y
                cycles.append((Y, mean, 1.0))
                del stack[-3:-1]

    # Residual half-cycles
    for i in range(len(stack) - 1):
        rng  = abs(stack[i+1] - stack[i])
        mean = (stack[i+1] + stack[i]) / 2
        cycles.append((rng, mean, 0.5))

    return cycles


# ══════════════════════════════════════════════════════════════
# DEGRADATION MODEL PARAMETERS
# ══════════════════════════════════════════════════════════════
R      = 8.314    # J/(mol·K) — universal gas constant
A_cal  = 64.2     # pre-exponential, calendar aging
Ea_cal = 28440    # J/mol — activation energy, calendar
eta    = 0.9      # SOC stress factor
A_cyc  = 0.3    # pre-exponential, cycle aging (Nf scale)
                  # NOTE: with correct cycle counting, 0.058 gives ~780 full cycles to EOL
                  # at 80% DOD and 25 C; ~0.30 gives ~4,000 (typical LFP: 3,000-6,000)
beta   = 1.4      # DOD exponent
Ea_cyc = 24500    # J/mol — activation energy, cycle
C0_Ah  = 10.0     # nominal capacity [Ah] — match your IDF
BATTERY_ZONE = "garage1"   # zone whose air temperature is used as the battery temperature
EOL    = 0.80     # end-of-life at 80% of C0


class BatteryDegradationPlugin(EnergyPlusPlugin):

    def __init__(self):
        super().__init__()

        # ── EMS handles ───────────────────────────────────────
        self.handles_ready      = False
        self.soc_handle         = None
        self.temp_handle        = None
        self.capacity_handle    = None

        # ── Degradation state ─────────────────────────────────
        self.Q_cal              = 0.0   # cumulative calendar loss [fraction]
        self.Q_cyc              = 0.0   # cumulative cycle loss [fraction]
        self.C_eff              = C0_Ah # effective capacity [Ah]

        # ── Daily accumulators ────────────────────────────────
        self.soc_history        = []    # SOC fraction samples this day (for rainflow)
        self.T_sum              = 0.0   # temperature sum this day [K]
        self.T_count            = 0     # number of temperature samples
        self.total_days         = 0     # integer days completed
        self.k_cal_history      = []    # daily k_cal values for running mean

        # ── Tracking ──────────────────────────────────────────
        self.last_hour          = -1    # detect hour change
        self.initialized        = False

    # ──────────────────────────────────────────────────────────
    def _get_handles(self, state) -> bool:
        """Initialize sensor and actuator handles. Returns True on success."""
        battery_name = "BatterySimple"   # ← change to match your IDF

        self.soc_handle = self.api.exchange.get_variable_handle(
            state,
            "Electric Storage Charge Fraction",
            battery_name
        )
        self.temp_handle = self.api.exchange.get_variable_handle(
            state,
            "Zone Mean Air Temperature",
            BATTERY_ZONE
        )
        self.capacity_handle = self.api.exchange.get_actuator_handle(
            state,
            "Electrical Storage Battery",
            "Maximum Module Capacity",
            battery_name
        )

        if -1 in (self.soc_handle, self.temp_handle, self.capacity_handle):
            self.api.runtime.issue_severe(
                state,
                "BatteryDegradationPlugin: one or more handles not found. "
                "Check battery name and zone name."
            )
            return False

        return True

    # ──────────────────────────────────────────────────────────
    def _calendar_aging(self, T_avg_K, soc_avg):
        """
        Cumulative calendar capacity loss up to current day.
        √t law: Q_cal(t) = mean(k_cal) * √t
        Returns the NEW total Q_cal (not an increment).
        """
        k_cal = (A_cal
                 * math.exp(-Ea_cal / (R * T_avg_K))
                 * math.exp(eta * soc_avg))
        self.k_cal_history.append(k_cal)
        k_mean = sum(self.k_cal_history) / len(self.k_cal_history)
        return k_mean * math.sqrt(self.total_days)

    # ──────────────────────────────────────────────────────────
    def _cycle_aging_increment(self, soc_frac_history, T_avg_K):
        """
        Incremental cycle capacity loss for one day via rainflow counting.
        soc_frac_history: list of SOC values in [0, 1] fraction (not Ah).
        """
        if len(soc_frac_history) < 3:
            return 0.0

        cycles = rainflow_count(soc_frac_history)
        Q_day  = 0.0

        for rng, mean, count in cycles:
            if rng < 0.02:   # ignore micro-cycles
                continue
            # Nf: cycles to failure — note negative exponent for Ea_cyc
            Nf    = A_cyc * (rng ** -beta) * math.exp(Ea_cyc / (R * T_avg_K))
            Nf    = max(Nf, 1.0)
            Q_day += count * rng / (2.0 * Nf)

        return Q_day

    # ──────────────────────────────────────────────────────────
    def on_begin_timestep_before_predictor(self, state) -> int:

        # ── Initialize handles once ───────────────────────────
        if not self.handles_ready:
            if not self.api.exchange.api_data_fully_ready(state):
                return 0
            if not self._get_handles(state):
                return 1
            self.handles_ready = True

        # ── Skip warmup and design days ───────────────────────
        if self.api.exchange.warmup_flag(state):
            return 0
        # Only run during actual simulation (not design days)  
        if self.api.exchange.current_environment_num(state) != 3:  # 3 = normal simulation
            return 0
        # ── Read current state ────────────────────────────────
        soc      = self.api.exchange.get_variable_value(state, self.soc_handle)
        T_zone   = self.api.exchange.get_variable_value(state, self.temp_handle)
        T_K      = T_zone + 273.15
        hour     = self.api.exchange.hour(state)
        day_year = self.api.exchange.day_of_year(state)

        # SOC is already a fraction [0,1] from "Electric Storage Charge Fraction"
        soc_frac = max(0.0, min(1.0, soc))

        # ── Accumulate within the day ─────────────────────────
        self.soc_history.append(soc_frac)
        self.T_sum   += T_K
        self.T_count += 1

        # ── Once per day: compute degradation ─────────────────
        # Trigger at hour 23 when the hour changes (end of day)
        if hour == 23 and self.last_hour != 23:

            self.total_days += 1
            T_avg   = self.T_sum / max(self.T_count, 1)
            soc_avg = sum(self.soc_history) / max(len(self.soc_history), 1)

            # Calendar aging — cumulative √t (returns new total)
            self.Q_cal = self._calendar_aging(T_avg, soc_avg)

            # Cycle aging — incremental via rainflow
            dQ_cyc = self._cycle_aging_increment(self.soc_history, T_avg)
            self.Q_cyc += dQ_cyc

            # Update effective capacity
            Q_total  = self.Q_cal + self.Q_cyc
            self.C_eff = C0_Ah * max(1.0 - Q_total, EOL)

            # Log daily update
            self.api.runtime.issue_warning(
                state,
                f"[MoBaMM] Day {self.total_days:3d} | "
                f"Q_cal={self.Q_cal*100:.4f}% | "
                f"Q_cyc={self.Q_cyc*100:.4f}% | "
                f"C_eff={self.C_eff:.4f} Ah"
                f"rainflow_count={rainflow_count(self.soc_history)}"
            )

            # Reset daily accumulators
            self.soc_history = []
            self.T_sum       = 0.0
            self.T_count     = 0

        self.last_hour = hour

        # ── Apply effective capacity via actuator ─────────────
        self.api.exchange.set_actuator_value(
            state, self.capacity_handle, self.C_eff
        )

        return 0