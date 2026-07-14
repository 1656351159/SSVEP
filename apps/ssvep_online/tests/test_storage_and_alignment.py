import json

import h5py
import numpy as np

from apps.ssvep_online.config import CAP_CHANNELS_64
from apps.ssvep_online.storage import SessionWriter
from apps.ssvep_online.worker import SampleAligner


def test_software_event_mapping_and_hdf5_lengths(tmp_path):
    session = tmp_path / "session"
    with SessionWriter(session, CAP_CHANNELS_64, 1000) as writer:
        eeg = np.zeros((20, 64), dtype=np.float32)
        start = writer.append_chunk(
            eeg,
            np.arange(20, dtype=np.int32),
            np.arange(100, 120, dtype=np.int64),
            np.arange(1_000_000, 1_020_000, 1_000, dtype=np.int64),
        )
        writer.mark_software_event(start + 3, 2)
        writer.mark_software_event(start + 15, 1)
        writer.log_event({"code": 2, "sample_index": 3})
        writer.log_result({"type": "PREDICTION", "trial_id": 1})

    with h5py.File(session / "raw_eeg.hdf5", "r") as h5:
        lengths = {name: len(h5[name]) for name in h5}
        assert set(lengths.values()) == {20}
        assert h5["software_event"][3] == 2
        assert h5["software_event"][15] == 1
        assert h5["hardware_trigger"][7] == 7
    assert json.loads((session / "events.jsonl").read_text(encoding="utf-8").strip())["code"] == 2


def test_aligner_selects_first_sample_not_earlier_than_flip():
    aligner = SampleAligner(max_samples=20)
    aligner.add(
        np.array([1_000, 2_000, 3_000, 4_000], dtype=np.int64),
        np.array([50, 51, 52, 53], dtype=np.int64),
        start_index=10,
    )
    mapped = aligner.align(2_001)
    assert mapped is not None
    assert mapped["sample_index"] == 12
    assert mapped["counter"] == 52
    assert mapped["mapping_error_ms"] >= 0
