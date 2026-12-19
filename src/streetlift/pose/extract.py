"""Extraction de pose avec Sports2D (RTMPose via rtmlib).

C'est le seul module qui lit une vidéo. Sports2D est une dépendance
optionnelle (`uv sync --extra pose`) : il n'est importé qu'au moment de
l'extraction, pour que le reste du paquet et les tests restent légers.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Réglages choisis pour une vidéo de profil d'un seul pratiquant :
# - toutes les personnes sont gardées, et le pratiquant est choisi ensuite
#   par `select_main_person` (la piste présente sur le plus d'images). Les
#   méthodes de tri de Sports2D font une moyenne sur les seules images où la
#   personne est présente : en salle, une piste d'une seconde près de la
#   caméra l'emportait sur le pratiquant suivi pendant 25 s ;
# - les longs trous restent vides (NaN) au lieu de répéter la dernière
#   valeur, pour ne pas inventer de mouvement ;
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
    keypoints_trc_files: tuple[Path, ...]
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
            "nb_persons_to_detect": "all",
            "person_ordering_method": "first_detected",
            "show_realtime_results": False,
            "save_vid": True,
            "save_img": False,
            "save_pose": True,
            # Doit rester vrai : Sports2D 0.8.35 plante sans calcul d'angles
            # quand il écarte une personne trop brève.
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
            "fill_large_gaps_with": "nan",
            "filter": False,
            "show_graphs": False,
            "save_graphs": False,
        },
        "kinematics": {"do_ik": False, "do_augmentation": False},
    }


def find_sports2d_outputs(output_dir: Path) -> Sports2DOutputs:
    """Repère les fichiers de points (un par personne) et la vidéo annotée.

    Lève `FileNotFoundError` si Sports2D n'a écrit aucun fichier de points,
    par exemple quand personne n'a été détecté.
    """
    output_dir = Path(output_dir)
    trc_files = tuple(sorted(output_dir.glob("*_px_person[0-9][0-9].trc")))
    if not trc_files:
        raise FileNotFoundError(
            f"Aucun fichier de points `*_px_personNN.trc` dans {output_dir}."
        )
    video = output_dir / f"{output_dir.name}.mp4"
    return Sports2DOutputs(
        output_dir=output_dir,
        keypoints_trc_files=trc_files,
        annotated_video=video if video.exists() else None,
    )


def needs_reencoding(declared_frames: int, readable_frames: int) -> bool:
    """Dit si une vidéo annonce plus d'images qu'OpenCV ne peut en lire.

    Fréquent avec les `.mov` de téléphone ou les captures d'écran (fréquence
    d'images variable) : Sports2D lit alors toute la vidéo, puis plante en
    dessinant la vidéo annotée sur une image manquante.
    """
    return readable_frames < declared_frames


def prepare_video(video_path: Path, work_dir: Path) -> Path:
    """Renvoie une vidéo lisible jusqu'au bout par Sports2D.

    Si la vidéo annonce plus d'images qu'elle n'en contient, ses images
    lisibles sont réécrites en MP4 à fréquence constante dans `work_dir`,
    sous le même nom de base. Sinon, la vidéo d'origine est renvoyée.
    """
    import cv2

    capture = cv2.VideoCapture(str(video_path))
    declared = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = capture.get(cv2.CAP_PROP_FPS)
    frames = []
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        frames.append(frame)
    capture.release()
    if not frames:
        raise ValueError(f"Aucune image lisible dans {video_path}.")
    if not needs_reencoding(declared, len(frames)):
        return video_path

    work_dir.mkdir(parents=True, exist_ok=True)
    output_path = work_dir / f"{video_path.stem}.mp4"
    height, width = frames[0].shape[:2]
    writer = cv2.VideoWriter(
        str(output_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    for frame in frames:
        writer.write(frame)
    writer.release()
    print(
        f"{video_path.name} : {declared} images annoncées, {len(frames)} lisibles ; "
        f"réencodée dans {output_path}"
    )
    return output_path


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
    video_path = prepare_video(video_path, Path(result_dir) / "video")
    Sports2D.process(build_sports2d_config(video_path, result_dir))
    return find_sports2d_outputs(Path(result_dir) / f"{video_path.stem}_Sports2D")
