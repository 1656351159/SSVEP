from apps.ssvep_online.config import (
    CAP_CHANNELS_64,
    OCCIPITAL_CHANNELS,
    OCCIPITAL_ONE_BASED,
    TARGET_FREQUENCIES,
    TARGET_PHASES_PI,
    OnlineConfig,
)


def test_fixed_twelve_target_table_and_analysis_window():
    assert TARGET_FREQUENCIES == (8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 8.2, 9.2, 10.2, 11.2)
    assert TARGET_PHASES_PI == (0.0, 0.5, 1.0, 1.5, 0.0, 0.5, 1.0, 1.5, 0.5, 1.0, 1.5, 0.0)
    config = OnlineConfig()
    assert config.visual_delay_samples == 140
    assert config.analysis_samples == 2000
    assert config.stimulus_seconds > config.visual_delay_seconds + config.analysis_window_seconds


def test_physical_occipital_inputs_are_not_list_positions():
    assert len(CAP_CHANNELS_64) == 64
    assert tuple(CAP_CHANNELS_64[index - 1] for index in OCCIPITAL_ONE_BASED) == OCCIPITAL_CHANNELS
