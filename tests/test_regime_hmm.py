import numpy as np

from backend.regime_hmm import HMMRegime


def test_calibrate_waits_for_enough_data():
    hmm = HMMRegime(n_states=3)
    hmm.calibrate([0.01] * 20)  # needs at least 30 for 3 states
    assert hmm.calibrated is False


def test_calibrate_respects_explicit_min_points():
    hmm = HMMRegime(n_states=3)
    hmm.calibrate([0.01] * 10, min_points=10)
    assert hmm.calibrated is True


def test_calibrate_and_update_outputs_valid_probs():
    hmm = HMMRegime(n_states=3)
    vols = np.linspace(0.001, 0.03, 90)
    hmm.calibrate(vols)
    assert hmm.calibrated is True

    state, probs = hmm.update(0.02)
    assert 0 <= state < 3
    assert probs.shape == (3,)
    assert np.isclose(float(probs.sum()), 1.0)


def test_update_recovers_from_non_finite_emission():
    hmm = HMMRegime(n_states=3)
    hmm.calibrated = True
    hmm.mu = np.array([0.001, 0.01, 0.02], dtype=float)
    hmm.sigma = np.array([0.0, 0.0, 0.0], dtype=float)
    state, probs = hmm.update(0.015)
    assert 0 <= state < 3
    assert np.all(np.isfinite(probs))
