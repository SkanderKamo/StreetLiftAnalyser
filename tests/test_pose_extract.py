from pathlib import Path

import pandas as pd
import pytest

from streetlift.pose import cli
from streetlift.pose.extract import (
    Sports2DOutputs,
    build_sports2d_config,
    find_sports2d_outputs,
)


def test_build_sports2d_config_targets_one_profile_video(tmp_path):
    video = tmp_path / "samples" / "dip_01.mp4"
    config = build_sports2d_config(video, tmp_path / "out")

    base = config["base"]
    assert base["video_input"] == ["dip_01.mp4"]
    assert Path(base["video_dir"]) == video.parent.resolve()
    assert Path(base["result_dir"]) == (tmp_path / "out").resolve()
    assert base["nb_persons_to_detect"] == 1
    assert base["show_realtime_results"] is False
    assert base["save_vid"] is True
    assert config["post-processing"]["filter"] is False
    assert config["px_to_meters_conversion"]["to_meters"] is False
    assert config["kinematics"]["do_ik"] is False


def test_find_sports2d_outputs(tmp_path, trc_text):
    output_dir = tmp_path / "dip_01_Sports2D"
    output_dir.mkdir()
    (output_dir / "dip_01_Sports2D_px_person00.trc").write_text(trc_text)
    (output_dir / "dip_01_Sports2D.mp4").write_bytes(b"")

    outputs = find_sports2d_outputs(output_dir)

    assert outputs.keypoints_trc.name == "dip_01_Sports2D_px_person00.trc"
    assert outputs.annotated_video == output_dir / "dip_01_Sports2D.mp4"


def test_find_sports2d_outputs_without_pose_raises(tmp_path):
    with pytest.raises(FileNotFoundError, match="person00"):
        find_sports2d_outputs(tmp_path)


def test_build_pose_tables_adds_chin_and_angles():
    keypoints = pd.DataFrame(
        {
            "frame": [0],
            "time_s": [0.0],
            "nose_x_px": [0.0],
            "nose_y_px": [0.0],
            "neck_x_px": [0.0],
            "neck_y_px": [40.0],
        }
    )
    keypoints_out, angles = cli.build_pose_tables(keypoints)
    assert keypoints_out.loc[0, "chin_y_px"] == pytest.approx(20.0)
    assert "right_elbow_angle_deg" in angles.columns


def test_main_writes_csv_files(tmp_path, monkeypatch, trc_text):
    # Remplace Sports2D par des sorties factices : aucune vidéo n'est lue.
    def fake_run_sports2d(video_path: Path, result_dir: Path) -> Sports2DOutputs:
        raw_dir = result_dir / f"{video_path.stem}_Sports2D"
        raw_dir.mkdir(parents=True)
        trc = raw_dir / f"{raw_dir.name}_px_person00.trc"
        trc.write_text(trc_text)
        video = raw_dir / f"{raw_dir.name}.mp4"
        video.write_bytes(b"fake")
        return Sports2DOutputs(raw_dir, trc, video)

    monkeypatch.setattr(cli, "run_sports2d", fake_run_sports2d)

    cli.main([str(tmp_path / "dip_01.mp4"), "-o", str(tmp_path / "outputs")])

    result_dir = tmp_path / "outputs" / "dip_01"
    angles = pd.read_csv(result_dir / "angles.csv")
    keypoints = pd.read_csv(result_dir / "keypoints.csv")
    assert len(angles) == len(keypoints) == 2
    assert "left_hip_angle_deg" in angles.columns
    assert (result_dir / "annotated.mp4").read_bytes() == b"fake"

    # `--reuse` relit les sorties existantes sans relancer Sports2D.
    monkeypatch.setattr(cli, "run_sports2d", None)
    cli.main([str(tmp_path / "dip_01.mp4"), "-o", str(tmp_path / "outputs"), "--reuse"])
