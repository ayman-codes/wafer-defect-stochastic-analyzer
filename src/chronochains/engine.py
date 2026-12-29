"""Race-Age Proxel engine for Phase 04.

Licensed under the MIT License.
"""

import logging
import math

from .physics import NormalHazard
from .proxel_sim import Proxel, ProxelTree

logger = logging.getLogger(__name__)

__all__ = ["ProxelEngine"]


def _require_positive_finite(value, name):
    """Validate that a numeric parameter is finite and positive."""
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be finite and positive.")


class ProxelEngine:
    """
    Race-Age discrete simulation model mapping concurrent stochastic events
    via probability elements (Proxels).
    """

    def __init__(self, dt: float):
        _require_positive_finite(dt, "dt")
        self.dt = dt
        self.tree = ProxelTree()
        self.hazard_s0 = NormalHazard(mu=150.0, sigma=25.0)
        self.hazard_s1 = NormalHazard(mu=120.0, sigma=20.0)
        self.throughput_s0 = 0.0
        self.throughput_s1 = 0.0
        self.current_time = 0.0
        self.tree.add(Proxel(state=1, age_vector=(0.0, 0.0), probability=1.0))
        logger.info(f"Proxel Engine initialized with dt={self.dt}")

    def step(self) -> None:
        """Discretizes and advances the stochastic process by dt.

        Raises:
            ValueError: If dt is not finite and positive.
            FloatingPointError: If a transition rate or result is
                non-finite, or probability mass would be lost without
                accounting. The previous state is left uncommitted.
        """
        _require_positive_finite(self.dt, "dt")
        next_tree = ProxelTree()
        next_tree.accumulated_loss = self.tree.accumulated_loss
        children_buffer = []
        throughput_s0_delta = 0.0
        throughput_s1_delta = 0.0
        expected_mass = sum(parent.probability for parent in self.tree)
        expected_mass += self.tree.accumulated_loss
        for parent in self.tree:
            if not math.isfinite(parent.probability) or parent.probability < 0:
                raise FloatingPointError("non-finite or negative proxel probability")
            age_s0, age_s1 = parent.age_vector
            rate_0 = self.hazard_s0.get_rate(age_s0 + self.dt / 2)
            rate_1 = self.hazard_s1.get_rate(age_s1 + self.dt / 2)
            if (
                not math.isfinite(rate_0)
                or not math.isfinite(rate_1)
                or rate_0 < 0
                or rate_1 < 0
            ):
                raise FloatingPointError("non-finite transition rate")
            prob_fire_s0 = rate_0 * self.dt
            prob_fire_s1 = rate_1 * self.dt
            total_fire_prob = prob_fire_s0 + prob_fire_s1
            if not math.isfinite(total_fire_prob):
                raise FloatingPointError("non-finite transition probability")
            if total_fire_prob > 1.0:
                scale = 1.0 / total_fire_prob
                prob_fire_s0 *= scale
                prob_fire_s1 *= scale
                prob_stay = 0.0
            else:
                prob_stay = 1.0 - total_fire_prob
            if prob_stay > 0.0:
                child_probability = parent.probability * prob_stay
                if not math.isfinite(child_probability):
                    raise FloatingPointError("non-finite transition result")
                children_buffer.append(
                    Proxel(
                        state=1,
                        age_vector=(age_s0 + self.dt, age_s1 + self.dt),
                        probability=child_probability,
                        rewards=parent.rewards,
                    )
                )
            if prob_fire_s0 > 0:
                flow = parent.probability * prob_fire_s0
                if not math.isfinite(flow):
                    raise FloatingPointError("non-finite transition result")
                throughput_s0_delta += flow
                children_buffer.append(
                    Proxel(
                        state=1,
                        age_vector=(0.0, age_s1 + self.dt),
                        probability=flow,
                        rewards=parent.rewards + 1,
                    )
                )
            if prob_fire_s1 > 0:
                flow = parent.probability * prob_fire_s1
                if not math.isfinite(flow):
                    raise FloatingPointError("non-finite transition result")
                throughput_s1_delta += flow
                children_buffer.append(
                    Proxel(
                        state=1,
                        age_vector=(age_s0 + self.dt, 0.0),
                        probability=flow,
                        rewards=parent.rewards + 1,
                    )
                )
        next_tree.batch_add(children_buffer)
        next_tree.prune()
        next_tree.merge(age_tolerance=1e-1)
        for proxel in next_tree.proxels:
            if not math.isfinite(proxel.probability) or proxel.probability < 0:
                raise FloatingPointError("non-finite transition result")
        accounted_mass = sum(proxel.probability for proxel in next_tree.proxels)
        accounted_mass += next_tree.accumulated_loss
        if (
            not math.isfinite(accounted_mass)
            or abs(accounted_mass - expected_mass) > 1e-6
        ):
            raise FloatingPointError("probability mass is not accounted for")
        self.tree = next_tree
        self.throughput_s0 += throughput_s0_delta
        self.throughput_s1 += throughput_s1_delta
        self.current_time += self.dt

    def run(self, total_time: float):
        """Executes the simulation to continuous completion."""
        if not math.isfinite(total_time) or total_time < 0:
            raise ValueError("total_time must be finite and non-negative.")
        _require_positive_finite(self.dt, "dt")
        if total_time == 0:
            return self.throughput_s0, self.throughput_s1
        steps = int(total_time / self.dt)
        for _ in range(steps):
            self.step()
        logger.info(f"Simulation completed. Final State Space Size: {len(self.tree)}")
        return self.throughput_s0, self.throughput_s1
