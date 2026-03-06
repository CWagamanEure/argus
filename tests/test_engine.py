import queue
import threading

from backend.engine import MarketEngine


def test_set_calibrate_after_enforces_positive_minimum():
    engine = MarketEngine(queue.Queue(), threading.Event())
    engine.set_calibrate_after(25)
    assert engine.calibrate_after == 25

    engine.set_calibrate_after(0)
    assert engine.calibrate_after == 1
