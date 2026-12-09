# Sources

Toute affirmation technique de l'application (seuil, critère, conseil) renvoie
à une source de cette liste. Les fichiers de `knowledge/rules/` citent une
source par son identifiant (première colonne) ; un test vérifie que chaque
identifiant cité existe ici.

## Niveaux de confiance

| Niveau | Signification |
| --- | --- |
| `regle` | Règlement de compétition (WSF, ISF, Final Rep). Fait foi pour la validité. |
| `etude` | Étude revue par des pairs. |
| `coach` | Guide ou contenu de coach, présenté comme un avis. |

## Liste

| Identifiant | Titre | Niveau | Consulté le | Remarque |
| --- | --- | --- | --- | --- |
| `isf-technical-rules-v6-1` | [ISF Technical Rules v6.1, édition anglaise](https://streetlifting.pro/legacy/uploads/isf-documents/isf-technical-rules-v6-1-en.pdf) | regle | 2026-12-09 | Texte officiel. En vigueur au 01/01/2027 ; la v6.0 s'applique jusqu'au 31/12/2026. Section 4.1 (traction, p. 11-15) et 4.2 (dip, p. 15-19). |
| `sportscategory-streetlifting` | [Streetlifting, sportscategory.info](https://www.sportscategory.info/en/articles/streetlifting) | regle | 2026-12-09 | Résumé de seconde main des règles WSF (édition du 2 février 2026) et ISF. Sert de source provisoire pour la WSF : critères marqués `a_confirmer`. |
| `wsf-technical-rules` | [Règles techniques WSF](https://wsf-federation.ru/tehnicheskie-pravila-sorevnovanij-po-stritliftingu/) | regle | 2026-12-09 | Page officielle ; le PDF anglais est hébergé sur Yandex Disk et n'a pas encore été lu. À utiliser pour confirmer les critères WSF. |
| `final-rep-rulebook` | [Final Rep Rulebook VI27.1](https://final-rep.com/rulebook) | regle | 2026-12-09 | Règlement Final Rep 2027 (PDF sur Google Drive), pas encore lu. |
| `mckenzie-2022-dip-variations` | [McKenzie et al. 2022, dips barres, banc et anneaux](https://pmc.ncbi.nlm.nih.gov/articles/PMC9603242/) | etude | 2026-12-09 | Non encore exploitée. |
| `mckenzie-2022-dip-fatigue` | [McKenzie et al. 2022, fatigue et dip](https://pubmed.ncbi.nlm.nih.gov/36361276/) | etude | 2026-12-09 | Non encore exploitée. |
| `dickie-2017-pullup-emg` | [Dickie et al. 2017, EMG des variantes de traction](https://winchester.elsevierpure.com/en/publications/electromyographic-analysis-of-muscle-activation-during-pull-up-va-3) | etude | 2026-12-09 | Non encore exploitée. |
| `pagnon-2021-pose2sim` | [Pagnon et al. 2021, précision de Pose2Sim](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8512754/) | etude | 2026-12-09 | Ordre de grandeur des erreurs d'une pose sans marqueurs ; justifie les tolérances du projet. |

## Seuils propres au projet

Les règlements décrivent des positions (« coudes tendus », « épaule sous le
coude ») sans marge de mesure. L'application, elle, mesure une pose estimée
sur une seule caméra, avec une erreur de quelques degrés à quelques
centimètres. Elle vise aussi à accompagner des pratiquants débutants plutôt
qu'à arbitrer une compétition.

Chaque seuil est donc marqué :

- `tolerance_source: rule` s'il est écrit dans le règlement ;
- `tolerance_source: project` s'il s'agit d'une tolérance choisie par le
  projet. Le champ `rationale` en donne la raison. Ces seuils sont
  provisoires et seront calibrés à l'étape 5 sur des vidéos réelles.

L'application ne doit jamais présenter un seuil `project` comme une exigence
de la fédération.
