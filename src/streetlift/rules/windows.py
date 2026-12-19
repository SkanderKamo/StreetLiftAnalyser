"""Images d'une répétition où chaque critère est vérifié.

Les critères de `knowledge/rules/` nomment des moments du mouvement
(`start`, `top`, `bottom`, `end`). Une répétition (`Rep`) est découpée sur
le coude en trois tenues utiles au jugement : coude tendu au départ, coude
plié, coude tendu à la fin. Le sens de `top` et `bottom` dépend de
l'exercice : en haut du dip, le coude est tendu ; en haut de la traction, il
est plié.
"""

from enum import StrEnum
from typing import Final

from streetlift.reps.segmentation import Rep
from streetlift.rules.knowledge import Exercise, Phase


class RepMoment(StrEnum):
    """Tenue d'une répétition sur laquelle une mesure est jugée."""

    START_HOLD = "start_hold"
    FLEXED = "flexed"
    END_HOLD = "end_hold"


MOMENTS_BY_PHASE: Final[dict[Exercise, dict[Phase, tuple[RepMoment, ...]]]] = {
    Exercise.DIP: {
        Phase.START: (RepMoment.START_HOLD,),
        Phase.TOP: (RepMoment.START_HOLD, RepMoment.END_HOLD),
        Phase.BOTTOM: (RepMoment.FLEXED,),
        Phase.END: (RepMoment.END_HOLD,),
    },
    Exercise.PULLUP: {
        Phase.START: (RepMoment.START_HOLD,),
        Phase.TOP: (RepMoment.FLEXED,),
        Phase.BOTTOM: (RepMoment.START_HOLD, RepMoment.END_HOLD),
        Phase.END: (RepMoment.END_HOLD,),
    },
}

MOMENT_LABELS: Final[dict[Exercise, dict[RepMoment, str]]] = {
    Exercise.DIP: {
        RepMoment.START_HOLD: "tenue de départ",
        RepMoment.FLEXED: "bas du dip",
        RepMoment.END_HOLD: "tenue finale",
    },
    Exercise.PULLUP: {
        RepMoment.START_HOLD: "suspension de départ",
        RepMoment.FLEXED: "haut de la traction",
        RepMoment.END_HOLD: "suspension finale",
    },
}


def moments_for(phases: tuple[Phase, ...], exercise: Exercise) -> list[RepMoment]:
    """Traduit les moments d'un critère en tenues, sans doublon, dans l'ordre."""
    moments: list[RepMoment] = []
    for phase in phases:
        for moment in MOMENTS_BY_PHASE[exercise][phase]:
            if moment not in moments:
                moments.append(moment)
    return sorted(moments, key=list(RepMoment).index)


def moment_frames(rep: Rep, moment: RepMoment) -> slice:
    """Renvoie les images d'une tenue de la répétition."""
    match moment:
        case RepMoment.START_HOLD:
            return slice(rep.start, rep.flexing_start)
        case RepMoment.FLEXED:
            return slice(rep.flexed_start, rep.flexed_end + 1)
        case RepMoment.END_HOLD:
            return slice(rep.extended_again, rep.end + 1)
