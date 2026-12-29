import pytest

pd = pytest.importorskip("pandas")
pytest.importorskip("lightgbm")
pytest.importorskip("catboost")
from finagent.risk import panel, split


def frame():
    return pd.DataFrame(
        dict(
            datetime_utc=pd.date_range("2025-01-01", periods=100).astype(str),
            close=100.0,
            volume=100.0,
            high=101.0,
            low=99.0,
        )
    )


def test_no_future():
    df = frame()
    clean = panel(df, "T")
    df.loc[75, "close"] = 90.0
    stressed = panel(df, "T")
    pd.testing.assert_frame_equal(
        clean.loc[:74].drop(columns="target"), stressed.loc[:74].drop(columns="target")
    )
    assert stressed.loc[70:74, "target"].sum() == 5
    assert stressed.loc[69, "target"] == 0
    train, test = split(stressed, "2025-03-20", "2025-04-15")
    assert len(train) and len(test) and train.end.max() < test.day.min()


def test_corrupt():
    x = frame()
    x.loc[1] = x.loc[0]
    with pytest.raises(ValueError):
        panel(x, "T")
