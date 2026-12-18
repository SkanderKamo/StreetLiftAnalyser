import pytest

# Même mise en forme que `make_trc_with_trc_data` de Sports2D.
_TRC_TEXT = (
    "PathFileType\t4\t(X/Y/Z)\tdemo_px_person00.trc\n"
    "DataRate\tCameraRate\tNumFrames\tNumMarkers\tUnits\tOrigDataRate\t"
    "OrigDataStartFrame\tOrigNumFrames\n"
    "30\t30\t2\t3\tm\t30\t0\t2\n"
    "Frame#\tTime\tHip\t\t\tRShoulder\t\t\tLBigToe\t\t\t\n"
    "\t\tX1\tY1\tZ1\tX2\tY2\tZ2\tX3\tY3\tZ3\n"
    "0\t0.0\t100.5\t200.0\t0.0\t110.0\t120.0\t0.0\t90.0\t400.0\t0.0\n"
    "1\t0.0333\t101.0\t201.0\t0.0\t\t\t0.0\t91.0\t401.0\t0.0\n"
)


@pytest.fixture
def trc_text() -> str:
    """Contenu d'un petit fichier TRC 2D au format Sports2D."""
    return _TRC_TEXT
