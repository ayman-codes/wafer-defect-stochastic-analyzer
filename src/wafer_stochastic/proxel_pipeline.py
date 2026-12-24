"""Phase 04 Proxel driver pipeline.

Licensed under the MIT License.
"""

import logging
import math
import sys

from . import engine as engine_module

logging.basicConfig(level=logging.WARNING)

__all__ = ["run_system_evaluation"]


def run_system_evaluation() -> int:
    """Run the documented Phase 04 sweep and return a process exit code."""
    try:
        print("=" * 60)
        print(" STOCHASTIC PROXEL ENGINE: WAFER QUALITY TESTER")
        print("=" * 60)
        simulation_duration = 3600.0
        delta_t_configs = [20.0, 10.0, 5.0, 2.0]
        defect_rate_s0 = 0.10
        defect_rate_s1 = 0.05
        print(f"Target Duration: {simulation_duration}s\n")
        print(
            f"{'dt (s)':<8} | {'Total Tested':<15} | {'Defective S0':<15} | "
            f"{'Defective S1':<15}"
        )
        print("-" * 60)
        for dt in delta_t_configs:
            engine = engine_module.ProxelEngine(dt=dt)
            throughput_s0, throughput_s1 = engine.run(total_time=simulation_duration)
            if not math.isfinite(throughput_s0) or not math.isfinite(throughput_s1):
                raise FloatingPointError("non-finite throughput result")
            total_tested = throughput_s0 + throughput_s1
            defective_s0 = throughput_s0 * defect_rate_s0
            defective_s1 = throughput_s1 * defect_rate_s1
            print(
                f"{dt:<8.1f} | {total_tested:<15.2f} | {defective_s0:<15.2f} | "
                f"{defective_s1:<15.2f}"
            )
        print("=" * 60)
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"Error: {exc}", file=sys.stderr)
        return 1
