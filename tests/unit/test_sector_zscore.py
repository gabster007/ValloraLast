from apps.api.app.api.v1.analysis import _sector_stats_metric


def test_sector_stats_metric_computes_zscore():
    stats = _sector_stats_metric('roe_percent', [10.0, 12.0, 8.0, 11.0], 13.0)
    assert stats['median'] == 10.5
    assert round(float(stats['mean']), 4) == 10.25
    assert stats['stddev'] is not None and stats['stddev'] > 0
    assert stats['z_score'] is not None and stats['z_score'] > 0


def test_sector_stats_metric_zero_std_returns_no_zscore():
    stats = _sector_stats_metric('roe_percent', [5.0, 5.0, 5.0, 5.0], 5.0)
    assert stats['median'] == 5.0
    assert stats['mean'] == 5.0
    assert stats['stddev'] == 0.0
    assert stats['z_score'] is None
