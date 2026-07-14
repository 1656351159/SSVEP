import queue
from collections import deque

from apps.ssvep_online.stimulus import StimulusApplication


def test_display_keeps_only_latest_ten_predictions():
    app = object.__new__(StimulusApplication)
    app.result_queue = queue.Queue()
    app.recent_results = deque(maxlen=10)
    app.prediction_count = 0
    app.errors = deque(maxlen=2)
    for trial_id in range(1, 12):
        app.result_queue.put({"type": "PREDICTION", "trial_id": trial_id})
    app._poll_results()
    assert app.prediction_count == 11
    assert [item["trial_id"] for item in app.recent_results] == list(range(2, 12))
