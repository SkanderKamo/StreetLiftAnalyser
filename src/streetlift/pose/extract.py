"""Extraction de pose avec Sports2D (RTMPose via rtmlib).

C'est le seul module qui lit une vidéo. Sports2D est une dépendance
optionnelle (`uv sync --extra pose`) : il n'est importé qu'au moment de
l'extraction, pour que le reste du paquet et les tests restent légers.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Réglages choisis pour une vidéo de profil d'un seul pratiquant :
# - une seule personne, la plus grande à l'image (le pratiquant, pas le
#   public ni les juges) ;
# - pas de filtrage par Sports2D : le lissage est fait par `reps/` (étape 4),
#   avec des paramètres testés ; on ne bouche que les trous courts ;
# - ni conversion en mètres, ni OpenSim : l'analyse se fait en pixels et en
#   rapports de longueurs (voir `knowledge/metrics.md`) ;
# - vidéo annotée conservée pour vérifier la détection à l'œil.
INTERP_GAP_MAX_FRAMES = 10


@dataclass(frozen=True)
class Sports2DOutputs:
    """Chemins des fichiers produits par Sports2D pour une vidéo."""

    output_dir: Path
    keypoints_trc: Path
    annotated_video: Path | None


def build_sports2d_config(video_path: Path, result_dir: Path) -> dict[str, Any]:
    """Construit la configuration Sports2D pour une vidéo de profil.

    Seules les clés qui diffèrent des valeurs par défaut de Sports2D sont
    données ; Sports2D complète le reste.
    """
    video_path = Path(video_path).resolve()
    return {
        "base": {
            "video_input": [video_path.name],
            "video_dir": str(video_path.parent),
            "result_dir": str(Path(result_dir).resolve()),
            "nb_persons_to_detect": 1,
            "person_ordering_method": "largest_size",
            "show_realtime_results": False,
            "save_vid": True,
            "save_img": False,
            "save_pose": True,
            "calculate_angles": True,
            "save_angles": True,
        },
        "pose": {
            "pose_model": "body_with_feet",
            "mode": "balanced",
            "blur_faces": False,
        },
        "px_to_meters_conversion": {
            "to_meters": False,
            "make_c3d": False,
            "save_calib": False,
        },
        "post-processing": {
            "interpolate": True,
            "interp_gap_smaller_than": INTERP_GAP_MAX_FRAMES,
            "filter": False,
            "show_graphs": False,
            "save_graphs": False,
        },
        "kinematics": {"do_ik": False, "do_augmentation": False},
    }


def find_sports2d_outputs(output_dir: Path) -> Sports2DOutputs:
    """Repère le fichier de points (personne 0) et la vidéo annotée.

    Lève `FileNotFoundError` si Sports2D n'a écrit aucun fichier de points,
    par exemple quand personne n'a été détecté.
    """
    output_dir = Path(output_dir)
    trc_files = sorted(output_dir.glob("*_px_person00.trc"))
    if not trc_files:
        raise FileNotFoundError(
            f"Aucun fichier de points `*_px_person00.trc` dans {output_dir}."
        )
    video = output_dir / f"{output_dir.name}.mp4"
    return Sports2DOutputs(
        output_dir=output_dir,
        keypoints_trc=trc_files[0],
        annotated_video=video if video.exists() else None,
    )


def run_sports2d(video_path: Path, result_dir: Path) -> Sports2DOutputs:
    """Lance Sports2D sur une vidéo et renvoie les chemins de ses sorties.

    Sports2D écrit dans `result_dir/<nom_vidéo>_Sports2D/`.
    """
    try:
        from Sports2D import Sports2D
    except ImportError as error:
        raise ImportError(
            "Sports2D n'est pas installé : lance `uv sync --extra pose`."
        ) from error

    video_path = Path(video_path)
    if not video_path.is_file():
        raise FileNotFoundError(f"Vidéo introuvable : {video_path}")
    Sports2D.process(build_sports2d_config(video_path, result_dir))
    return find_sports2d_outputs(Path(result_dir) / f"{video_path.stem}_Sports2D")
