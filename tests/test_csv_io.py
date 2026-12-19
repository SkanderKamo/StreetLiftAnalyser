import pandas as pd

from streetlift.csv_io import round_for_csv, write_csv


def _table() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "frame": [0, 1],
            "time_s": [0.0, 1 / 60],
            "left_elbow_angle_deg": [170.12345, 90.98765],
            "phase": ["lockout", None],
        }
    )


def test_round_for_csv_keeps_more_decimals_for_times():
    rounded = round_for_csv(_table())
    assert rounded["time_s"].tolist() == [0.0, 0.0167]
    assert rounded["left_elbow_angle_deg"].tolist() == [170.12, 90.99]
    assert rounded["frame"].tolist() == [0, 1]
    assert rounded["phase"].tolist()[0] == "lockout"


def test_write_csv_round_trip(tmp_path):
    path = tmp_path / "table.csv"
    write_csv(_table(), path)
    read = pd.read_csv(path)
    assert read["time_s"].tolist() == [0.0, 0.0167]
    assert "Unnamed: 0" not in read.columns
