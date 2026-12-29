"""Normal hazard-rate physics for the Phase 04 Proxel engine.

Licensed under the MIT License.
"""

import logging
import math

from scipy.stats import norm

logger = logging.getLogger(__name__)

__all__ = ["NormalHazard"]


class NormalHazard:
    """
    Computes the instantaneous rate function (IRF) for Normal Distributions.
    Logic: hazard(t) = f(t) / (1 - F(t))
    """

    def __init__(self, mu: float, sigma: float):
        if not math.isfinite(mu):
            raise ValueError("mu must be finite.")
        if not math.isfinite(sigma) or sigma <= 0:
            raise ValueError("sigma must be finite and positive.")
        self.mu = mu
        self.sigma = sigma

    def get_rate(self, age: float) -> float:
        """Return f(age) / survival(age), or infinity in the far tail."""
        survival = norm.sf(age, self.mu, self.sigma)
        if survival < 1e-7:
            logger.debug(f"Survival {survival} below threshold. Returning infinity.")
            return float("inf")
        pdf = norm.pdf(age, self.mu, self.sigma)
        return pdf / survival
