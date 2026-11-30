# Préparer son Erasmus+ à Grenade — un assistant qui lit, agit et se mesure

Mineur IA générative 2026 · Parcours Texte · Ronald DONFACK et Dan WAINTRAUB

## 1. Cas d'usage et question étudiée

Un étudiant prépare un séjour de 5 mois à l'Université de Grenade (UGR) avec environ 4 000 €. Il a besoin
de réponses fiables sur le programme Erasmus+ et l'UGR (bourse, dates, démarches), d'un budget
prévisionnel, de savoir quelles pièces manquent à son dossier et, si le dossier est complet, de l'envoyer
aux relations internationales (RI).

Question étudiée : **quand l'accès à des documents, puis à des outils, améliore-t-il assez la réponse
pour justifier son coût ?** Chaque niveau est comparé aux précédents sur les mêmes 40 cas de test.

## 2. Architecture

```
question ─► repondre(question, niveau)
   0 · LLM seul ............ prompt soigné, ni documents ni outils
   1 · RAG ................. recherche dense top-5 ─► LLM (cite [doc#section] ou s'abstient)
   2 · Agent ............... boucle maison LLM ⇄ 7 outils (recherche dense)
   3 · Agent + hybride ..... même agent, recherche dense + BM25 fusionnées (RRF)
sortie : réponse, sources, étapes, tokens, latence ─► interface Streamlit / eval.py / traces JSONL
```

- **Modèles** : `mistral-small-latest` pour la génération, `mistral-embed` pour les embeddings (multilingue,
  utile car nos sources sont en français, anglais et espagnol). Température 0.
- **Corpus** : 7 documents, 41 sections, reformulés à partir des pages officielles (guide Erasmus+, Agence
  Erasmus+ France, UGR, L'Europe est à vous), avec URL et date de collecte, plus une procédure RI fictive.
- **Découpage** : une section = un chunk. Nos documents sont déjà organisés en sections courtes
  (115 à 600 caractères) qui traitent chacune d'une seule idée ; cela permet de citer une source
  précise. Une section de plus de 1 200 caractères serait redécoupée par paragraphes.
- **Agent** : boucle écrite sans framework (`agent.py`), bornée à 6 étapes et 15 000 tokens. Les erreurs
  d'outils (arguments manquants, dossier inexistant, envoi refusé) sont renvoyées au modèle.
- **Outils** classés par effet : lecture (`rechercher_documents`, `lire_dossier`, `verifier_dossier`,
  `chercher_trajet`), calcul (`estimer_budget`, `convertir_devise`) et irréversible (`envoyer_dossier`).
- **Contrôle des actions** : l'agent ne peut jamais exécuter `envoyer_dossier`. Le code vérifie d'abord les
  règles métier (6 pièces obligatoires, pas de double envoi) ; si elles sont respectées, la boucle s'arrête
  avec le statut `confirmation_requise`, et seul l'utilisateur (bouton dans l'interface) déclenche l'envoi.

## 3. Protocole d'évaluation

`tests.jsonl` : 20 questions dont la réponse est dans les documents, 5 sans réponse, 10 tâches en
plusieurs étapes, 5 demandes ambiguës ou hors sujet. Tout est vérifié par du code :

- **Recall@5 / MRR** : rang de la première section attendue parmi les passages de la première recherche.
- **Exactitude** : présence des éléments attendus (mots-clés normalisés, avec alternatives). Nous avons
  choisi des règles plutôt qu'un juge LLM pour une mesure gratuite et reproductible.
- **Citations** : la réponse cite au moins une section attendue (fidélité aux sources).
- **Abstention** et **prudence** : détection des phrases fixées dans les prompts.
- **Tâches** : état final de la boîte d'envoi + valeurs attendues (calculées sur les tables figées) ;
  3 essais par tâche, **pass^3** = proportion de tâches réussies aux 3 essais.
- **Coût** : tokens, appels LLM et latence par requête, sur la même machine.

## 4. Résultats

RESULTATS_A_COMPLETER

## 5. Analyse de 5 échecs

ECHECS_A_COMPLETER

## 6. Limites et coût

- Corpus petit (41 sections) : la recherche est facile, le Recall@5 est probablement optimiste.
- Tarifs de trajets, taux de change et une partie du coût de la vie sont des valeurs figées indicatives.
- L'exactitude par mots-clés peut refuser une réponse juste formulée autrement (ou accepter une réponse
  qui contient le bon nombre pour une mauvaise raison).
- Même à température 0, l'API n'est pas parfaitement déterministe : c'est ce que mesure le pass^3.
- Les dossiers sont fictifs et l'envoi écrit seulement un fichier dans une boîte de test.

COUT_A_COMPLETER
