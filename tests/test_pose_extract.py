from pathlib import Path

import pandas as pd
import pytest

from streetlift.pose import cli
from streetlift.pose.extract import (
    Sports2DOutputs,
    build_sports2d_config,
    find_sports2d_outputs,
    needs_reencoding,
    prepare_video,
)


def _deleted_person_trc(trc_text: str) -> str:
    """TRC d'une personne écartée par Sports2D : coordonnées à zéro."""
    header = trc_text.splitlines()[:5]
    rows = [f"{i}\t{i / 30:.4f}" + "\t0.0" * 9 for i in range(2)]
    return "\n".join(header + rows) + "\n"


def test_build_sports2d_config_targets_one_profile_video(tmp_path):
    video = tmp_path / "samples" / "dip_01.mp4"
    config = build_sports2d_config(video, tmp_path / "out")

    base = config["base"]
    assert base["video_input"] == ["dip_01.mp4"]
    assert Path(base["video_dir"]) == video.parent.resolve()
    assert Path(base["result_dir"]) == (tmp_path / "out").resolve()
    # Toutes les personnes sont gardées : le choix se fait ensuite.
    assert base["nb_persons_to_detect"] == "all"
    assert base["calculate_angles"] is True
    assert base["show_realtime_results"] is False
    assert base["save_vid"] is True
    assert config["post-processing"]["filter"] is False
    assert config["post-processing"]["fill_large_gaps_with"] == "nan"
    assert config["px_to_meters_conversion"]["to_meters"] is False
    assert config["kinematics"]["do_ik"] is False


def test_find_sports2d_outputs(tmp_path, trc_text):
    output_dir = tmp_path / "dip_01_Sports2D"
    output_dir.mkdir()
    for i in (1, 0):
        (output_dir / f"dip_01_Sports2D_px_person{i:02d}.trc").write_text(trc_text)
    (output_dir / "dip_01_Sports2D_m_person00.trc").write_text(trc_text)
    (output_dir / "dip_01_Sports2D.mp4").write_bytes(b"")

    outputs = find_sports2d_outputs(output_dir)

    assert [p.name for p in outputs.keypoints_trc_files] == [
        "dip_01_Sports2D_px_person00.trc",
        "dip_01_Sports2D_px_person01.trc",
    ]
    assert outputs.annotated_video == output_dir / "dip_01_Sports2D.mp4"


def test_find_sports2d_outputs_without_pose_raises(tmp_path):
    with pytest.raises(FileNotFoundError, match="personNN"):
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
        # Piste 0 : personne écartée (zéros) ; piste 1 : le pratiquant.
        brief = raw_dir / f"{raw_dir.name}_px_person00.trc"
        brief.write_text(_deleted_person_trc(trc_text))
        main = raw_dir / f"{raw_dir.name}_px_person01.trc"
        main.write_text(trc_text)
        video = raw_dir / f"{raw_dir.name}.mp4"
        video.write_bytes(b"fake")
        return Sports2DOutputs(raw_dir, (brief, main), video)

    monkeypatch.setattr(cli, "run_sports2d", fake_run_sports2d)

    cli.main([str(tmp_path / "dip_01.mp4"), "-o", str(tmp_path / "outputs")])

    result_dir = tmp_path / "outputs" / "dip_01"
    angles = pd.read_csv(result_dir / "angles.csv")
    keypoints = pd.read_csv(result_dir / "keypoints.csv")
    assert len(angles) == len(keypoints) == 2
    assert "left_hip_angle_deg" in angles.columns
    # C'est bien la piste du pratiquant qui est gardée, pas celle à zéro.
    assert keypoints.loc[0, "hip_x_px"] == pytest.approx(100.5)
    assert (result_dir / "annotated.mp4").read_bytes() == b"fake"

    # `--reuse` relit les sorties existantes sans relancer Sports2D.
    monkeypatch.setattr(cli, "run_sports2d", None)
    cli.main([str(tmp_path / "dip_01.mp4"), "-o", str(tmp_path / "outputs"), "--reuse"])


@pytest.mark.parametrize(
    ("declared", "readable", "expected"),
    [(685, 681, True), (1180, 1180, False), (10, 12, False)],
)
def test_needs_reencoding(declared, readable, expected):
    assert needs_reencoding(declared, readable) is expected


def test_prepare_video_keeps_a_readable_video(tmp_path):
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    video = tmp_path / "clip.mp4"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 30, (32, 24))
    for value in range(5):
        writer.write(np.full((24, 32, 3), value * 40, dtype=np.uint8))
    writer.release()
    assert prepare_video(video, tmp_path / "work") == video
    assert not (tmp_path / "work").exists()


def test_prepare_video_without_frames_raises(tmp_path):
    pytest.importorskip("cv2")
    empty = tmp_path / "empty.mov"
    empty.write_bytes(b"")
    with pytest.raises(ValueError, match="Aucune image"):
        prepare_video(empty, tmp_path / "work")
