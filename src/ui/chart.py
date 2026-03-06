from datetime import datetime
from matplotlib.patches import Rectangle
import matplotlib.ticker as mticker


class CandleChart:
    def __init__(self, ax, canvas):
        self.ax = ax
        self.canvas = canvas

    def draw(self, candles, cur, pair_label, total_candles):
        ax = self.ax
        ax.clear()
        ax.set_facecolor("#161b22")
        ax.grid(True, alpha=0.2, color="#30363d", linestyle="--")
        ax.tick_params(colors="#8b949e", labelsize=9)
        ax.ticklabel_format(axis="y", style="plain", useOffset=False)
        ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.2f"))
        for spine in ax.spines.values():
            spine.set_color("#30363d")

        bars = list(candles)
        if cur is not None:
            bars.append(cur)

        if not bars:
            ax.set_title("Waiting for data...", color="#c9d1d9", fontsize=12, fontweight="bold")
            self.canvas.draw_idle()
            return

        lows = [b["l"] for b in bars]
        highs = [b["h"] for b in bars]
        y_min, y_max = min(lows), max(highs)
        pad = max((y_max - y_min) * 0.1, 0.01)
        y_min -= pad
        y_max += pad

        BG = ["#2ea043", "#d29922", "#f85149"]
        width = 0.6

        for i, b in enumerate(bars):
            o, h, l, c = b["o"], b["h"], b["l"], b["c"]
            regime = max(0, min(int(b.get("regime", 0)), 2))

            ax.add_patch(
                Rectangle(
                    (i - 0.5, y_min),
                    1.0,
                    (y_max - y_min),
                    facecolor=BG[regime],
                    edgecolor="none",
                    alpha=0.10,
                    zorder=0,
                )
            )

            up = c >= o
            body_color = "#3fb950" if up else "#f85149"
            edge_color = "#7ee787" if up else "#ff7b72"

            body_bottom = min(o, c)
            body_height = max(abs(c - o), 0.0001)

            ax.add_patch(
                Rectangle(
                    (i - width / 2, body_bottom),
                    width,
                    body_height,
                    facecolor=body_color,
                    edgecolor=edge_color,
                    linewidth=1.5,
                    alpha=0.9,
                    zorder=2,
                )
            )

            ax.plot([i, i], [l, body_bottom], color=edge_color, linewidth=1.5, zorder=1)
            ax.plot(
                [i, i], [body_bottom + body_height, h], color=edge_color, linewidth=1.5, zorder=1
            )

        x_labels = [datetime.fromtimestamp(b["t"]).strftime("%H:%M:%S") for b in bars]
        ax.set_xticks(range(len(bars)))
        ax.set_xticklabels(x_labels, rotation=45, ha="right", fontsize=8, color="#8b949e")

        ax.set_ylim(y_min, y_max)
        ax.set_xlim(-0.5, max(len(bars) - 0.5, 5))
        ax.set_ylabel("Price", color="#8b949e")
        ax.set_xlabel("Time", color="#8b949e")

        label = pair_label or ""
        ax.set_title(
            f"{label} | Shown: {len(bars)} | Total closed: {total_candles}",
            color="#c9d1d9",
            fontsize=12,
            fontweight="bold",
        )

        def _fmt_price(y: float) -> str:
            ay = abs(y)
            if ay >= 1000:
                return f"{y:,.2f}"
            if ay >= 100:
                return f"{y:,.2f}"
            if ay >= 1:
                return f"{y:,.2f}"
            if ay >= 0.01:
                return f"{y:,.4f}"
            return f"{y:,.6f}"

        self.ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda y, _pos: _fmt_price(y)))
        self.ax.figure.tight_layout()
        self.canvas.draw_idle()
