# StreetLiftAnalyser

[![CI](https://github.com/SkanderKamo/StreetLiftAnalyser/actions/workflows/ci.yml/badge.svg)](https://github.com/SkanderKamo/StreetLiftAnalyser/actions/workflows/ci.yml)

Analyse technique du **streetlifting** (dips et tractions lestés) à partir d'une
simple vidéo de profil.

## Vision

Un juge de compétition regarde trois choses : l'amplitude, le verrouillage et
la régularité. StreetLiftAnalyser veut donner ce regard à n'importe quel
pratiquant, avec son téléphone :

1. **Découper** la vidéo en répétitions et en phases (verrouillage, descente,
   bas, montée).
2. **Juger** chaque répétition selon les règlements WSF et ISF (menton
   au-dessus de la barre, profondeur du dip, coudes tendus), avec la raison
   d'un éventuel refus.
3. **Comparer** les courbes d'angles du pratiquant à celles d'athlètes de
   référence du classement Official Streetlifting.

Chaque retour cite sa source et son niveau de confiance : règlement, étude
scientifique ou avis de coach.

## Démo

À venir (étape 8).

## Résultats

À venir.

## Fonctionnement prévu

```
vidéo de profil
   └─ pose/     points du corps (Sports2D, RTMPose) → angles par image
      └─ reps/     lissage → répétitions → phases
         ├─ rules/    validité de chaque répétition (knowledge/rules/*.yaml)
         └─ compare/  écarts avec les athlètes de référence
```

L'avancement détaillé est dans [PLAN.md](PLAN.md).

## Installation

Le projet utilise [uv](https://docs.astral.sh/uv/) et Python 3.12.

```bash
uv sync
```

## Commandes

```bash
uv run pytest                                  # tests
uv run ruff check . && uv run ruff format .    # lint et format
uv run streamlit run app/main.py               # démo (étape 8)
```

## Structure

```
knowledge/        base théorique sourcée (règles YAML, sources)
data/reference/   angles extraits des athlètes de référence
src/streetlift/   pose, reps, rules, compare
app/              démo Streamlit
tests/            tests sur des séries d'angles synthétiques
```

## Données et sources

- Aucune vidéo d'athlète n'est stockée dans le dépôt : seuls les angles
  extraits sont conservés, avec la source (URL, compétition, date).
- Toute affirmation technique renvoie à [knowledge/sources.md](knowledge/sources.md).
- Chaque critère de règlement est un fichier YAML de
  [knowledge/rules/](knowledge/rules/) : exercice, fédération, phase, mesure,
  seuil, section du règlement citée, niveau de confiance et état de
  vérification. Les mesures sont définies dans
  [knowledge/metrics.md](knowledge/metrics.md).
- Les seuils distinguent l'exigence du règlement (`rule`) de la tolérance
  choisie par le projet (`project`), plus souple, pour absorber l'erreur de la
  pose et accompagner des pratiquants débutants.
- Critères ISF vérifiés sur le règlement officiel v6.1 ; critères WSF tirés
  d'un résumé de seconde main, en attente de confirmation.

## Limites connues

- Une seule caméra de profil mesure mal la rotation et la symétrie
  gauche-droite.
- Le lest (ceinture, chaîne) peut gêner la détection des hanches.
- Les différences de morphologie faussent la comparaison d'angles bruts : on
  compare des profils de courbe normalisés.

## Licence

MIT, voir [LICENSE](LICENSE).
