import numpy as np


class HMMRegime:
    """
    3-state HMM filter with Gaussian emissions on a volatility feature.
    - calibrate(vols): initialize mu/sigma per regime from historical vols
    - update(vol): forward-filter update returns (state, prob)
    """

    def __init__(self, n_states=3, sticky=0.97, min_sigma=1e-6):
        assert n_states >= 2
        self.n_states = n_states
        self.min_sigma = float(min_sigma)

        # sticky transition matrix: high prob to stay in same regime
        off = (1.0 - sticky) / (self.n_states - 1)
        self.A = np.full((self.n_states, self.n_states), off, dtype=float)
        np.fill_diagonal(self.A, sticky)

        # prior and current filtered probs
        self.pi = np.full(self.n_states, 1.0 / self.n_states, dtype=float)
        self.alpha = self.pi.copy()

        # Emissions params (vol feature)
        self.mu = np.linspace(0.001, 0.01, self.n_states)
        self.sigma = np.full(self.n_states, 0.002, dtype=float)

        self.calibrated = False

        self.bg_colors = ["#2ea043", "#d29922", "#f85149"]

    def calibrate(self, vols, min_points=None):
        vols = np.asarray(vols, dtype=float)
        vols = vols[np.isfinite(vols)]
        needed = self.n_states * 10 if min_points is None else max(1, int(min_points))
        if vols.size < needed:
            return  # waiting on data

        vols_sorted = np.sort(vols)
        buckets = np.array_split(vols_sorted, self.n_states)

        mu = []
        sigma = []
        for b in buckets:
            m = float(np.mean(b))
            s = float(np.std(b, ddof=1)) if b.size > 1 else self.min_sigma
            mu.append(m)
            sigma.append(max(s, self.min_sigma))

        self.mu = np.array(mu, dtype=float)
        self.sigma = np.array(sigma, dtype=float)
        self.alpha = self.pi.copy()
        self.calibrated = True

    def _gaussian_liklihood(self, x):
        x = float(x)

        sig = np.maximum(self.sigma, self.min_sigma)
        z = (x - self.mu) / sig

        coef = 1.0 / (np.sqrt(2.0 * np.pi) * sig)
        return coef * np.exp(-0.5 * z * z)

    def update(self, vol):
        b = self._gaussian_liklihood(vol) + 1e-18

        pred = self.alpha @ self.A
        post = pred * b
        s = post.sum()
        if s <= 0 or not np.isfinite(s):
            post = self.pi.copy()
            s = post.sum()

        self.alpha = post / s
        state = int(np.argmax(self.alpha))
        return state, self.alpha.copy()
