# Project Plan — Wafer Defect Stochastic Analyzer (Master, Orchestrator-Owned)

Two upstream sources feed a wafer tester that logs timestamps and binary outcomes. This roadmap records benchmark constraints and follow-up work; live status is in [STATE.md](STATE.md).

## Track B1 baseline

- **W-A1 reserved:** HMM raw Forward/Viterbi/Beam underflow, no Forward–Backward posterior API or constructor stochastic validation.
- **W-A2 reserved:** CTMC Euler `P = I + Q·dt`; DTMC boolean/warning and steady-state fallbacks for periodic or reducible chains.
- Phase 03 is a GSPN-inspired two-state CTMC bridge. Phase 06 has equal emissions and uses timing to distinguish sources; preserve its first `Delta_T` behavior and keep its Proxel API separate from Phase 04.

## Roadmap

1. **Close W-A3:** confirm the exact pushed SHA in CI. The root package, legacy shims, consolidated protocol data, MIT licence, shared gate, and Phase 04/06 fixes are in the release candidate.
2. **Run Track B1:** record the baseline SHA, commands, data, and seed settings. Evaluate before changing any reserved behavior.
3. **After Track B1:** plan W-A1 (log-space HMM, posteriors, validation) and W-A2 (uniformization checked against `expm`, explicit DTMC ergodicity handling). Separately assess demo failure signaling, GUI threading, and Phase 06 fold-state reuse; reuse alone did not establish leakage.
4. **Public polish:** add reproducible results and focused plots, a README gallery, and concise contribution instructions. Report results with parameters, seeds, and evidence; document only verified protocol provenance.
