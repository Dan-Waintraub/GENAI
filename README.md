# Préparer son Erasmus+ à Grenade

Projet du mineur IA générative 2026, **parcours Texte** : un assistant qui lit, agit et se mesure.

Binôme : Ronald DONFACK et Dan WAINTRAUB

Cas d'usage : un étudiant prépare un séjour de 5 mois à l'Université de Grenade avec environ 4 000 €.
L'assistant répond aux questions sur le programme Erasmus+ et l'UGR, estime le budget, repère les pièces
manquantes du dossier et, si le dossier est complet, propose de l'envoyer aux relations internationales
(boîte de test), **après confirmation de l'utilisateur**.

## Les 4 niveaux

| Niveau | Description |
|---|---|
| 0 · LLM seul | prompt soigné, ni documents ni outils : la référence à battre |
| 1 · RAG | découpage par section, embeddings (`text-embedding-3-small` ou `mistral-embed`), recherche dense top-5, réponse qui cite `[document#section]`, abstention si rien n'est trouvé |
| 2 · Agent | boucle écrite sans framework (`agent.py`), bornée à 6 étapes et 15 000 tokens, 7 outils décrits par un schéma JSON |
| 3 · Extension | même agent, mais la recherche est **hybride** (dense + BM25, fusion RRF), mesurée contre le niveau 2 |

Les quatre niveaux sont disponibles dans l'interface et dans `eval.py` grâce à la même fonction `repondre(question, niveau)`.

### Outils de l'agent (classés par effet)

| Outil | Effet |
|---|---|
| `rechercher_documents` | lecture |
| `lire_dossier`, `verifier_dossier`, `chercher_trajet` | lecture |
| `estimer_budget`, `convertir_devise` | calcul (tables figées) |
| `envoyer_dossier` | **irréversible** : règles métier vérifiées par le code (dossier complet, pas de double envoi), puis confirmation de l'utilisateur |

L'agent ne peut jamais exécuter lui-même `envoyer_dossier` : la boucle s'arrête avec le statut
`confirmation_requise`, et c'est l'interface (bouton « Confirmer l'envoi ») ou l'utilisateur simulé de
l'évaluation qui exécute l'action.

## Architecture

```
question ──► niveaux.repondre(question, niveau)
               ├─ 0 : llm.chat(prompt)
               ├─ 1 : rag.Recherche.dense ─► passages ─► llm.chat(prompt + passages)
               └─ 2/3 : agent.lancer_agent ─► boucle LLM ⇄ outils (outils.py)
                                               └─ recherche dense (2) ou hybride (3)
résultat (réponse, sources, étapes, tokens, latence) ──► app.py / eval.py / traces JSONL
```

| Fichier | Rôle |
|---|---|
| `config.py` | fournisseur (OpenAI, Mistral ou Gemini), modèles, chemins, limites de l'agent |
| `llm.py` | appels chat et embeddings (librairie `openai`, compatible avec les API Mistral et Gemini) |
| `rag.py` | découpage du corpus, index d'embeddings, recherche dense, BM25 et hybride |
| `outils.py` | fonctions et schémas JSON des outils, règles métier |
| `agent.py` | boucle de l'agent (sans framework) |
| `prompts.py` | prompts des niveaux |
| `niveaux.py` | point d'entrée commun aux 4 niveaux + traces |
| `eval.py` | évaluation sur `tests.jsonl` et tableau des résultats |
| `app.py` | interface Streamlit |

## Données

- `corpus/` : 7 documents en markdown (41 sections). Ce sont des extraits **reformulés** des pages
  officielles (guide Erasmus+, Agence Erasmus+ France, Université de Grenade, L'Europe est à vous).
  Chaque document garde son URL et sa date de collecte (30/11/2026). `procedure_ri_ecole.md` est une
  procédure **fictive** que nous avons écrite pour définir les pièces obligatoires du dossier.
- `data/` : tables figées pour que les calculs soient reproductibles (coût de la vie, taux de change,
  trajets) et 5 dossiers étudiants **fictifs** (D01 à D05).

## Installation

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux / Mac : source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # Linux / Mac : cp .env.example .env   puis renseigner la clé
```

Au premier lancement, les embeddings du corpus sont calculés puis enregistrés dans `index/`.

## Utilisation

```bash
streamlit run app.py     # interface
python eval.py           # évaluation complète des 4 niveaux -> resultats/tableau.md
python eval.py --niveaux 2 3 --essais 3
python eval.py --tableau # recalcule le tableau à partir des résultats déjà enregistrés
python eval.py --recherche  # test complémentaire : dense / BM25 / hybride sans LLM
```

## Protocole d'évaluation

`tests.jsonl` contient 40 cas :

| Type | Nombre | Ce qui est vérifié (par du code) |
|---|---|---|
| `document` | 20 | section attendue dans le top-5 (Recall@5, MRR), mots-clés de la bonne réponse (exactitude), section attendue citée (citations) |
| `absente` | 5 | phrase d'abstention |
| `tache` | 10 | état final : contenu de la boîte d'envoi + valeurs attendues dans la réponse ; 3 essais par tâche (pass^3) |
| `ambigu` / `hors_sujet` | 5 | question de précision ou refus |

Les tâches ne sont lancées qu'aux niveaux 2 et 3 (les niveaux 0 et 1 n'ont pas d'outils).
L'exactitude est mesurée par des règles (mots-clés normalisés) plutôt que par un juge LLM, pour que
la mesure soit simple et reproductible. Les valeurs attendues des tâches ont été calculées avec les
tables figées de `data/`.

Sorties :
- `resultats/resultats_niveauN.jsonl` : résultat brut de chaque cas ;
- `traces/traces_niveauN.jsonl` : trace complète (étapes, outils, arguments, tokens, durée) ;
- `resultats/tableau.md` : tableau comparatif des niveaux.

## Résultats (gpt-6-luna, clé fournie par l'enseignant)

| Niveau | Recall@5 | MRR | Exactitude | Citations | Abstention | Prudence | Succès tâches | pass^3 | Tokens / requête | Latence |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 · LLM seul | — | — | 50 % | — | 80 % | 100 % | — | — | 218 | 1,0 s |
| 1 · RAG | 100 % | 0,95 | 100 % | 100 % | 100 % | 100 % | — | — | 829 | 1,3 s |
| 2 · Agent | 100 % | 0,95 | 100 % | 100 % | 100 % | 80 % | 100 % | 100 % | 2 606 | 2,8 s |
| 3 · Agent + hybride | 100 % | 0,93 | 100 % | 100 % | 100 % | 80 % | 100 % | 100 % | 2 533 | 2,7 s |

Test complémentaire de recherche seule (`tests_recherche.jsonl`, 16 requêtes avec des intitulés exacts) :
Recall@1 de 81 % en dense contre 100 % en hybride. Analyse complète dans `rapport/rapport.pdf`.

## Limites connues

- Le corpus est petit (41 sections) : la recherche est facile et le Recall@5 est sûrement optimiste.
- Les tarifs de trajets, les taux de change et une partie du coût de la vie sont des valeurs figées
  indicatives, pas des données en temps réel.
- L'exactitude par mots-clés peut compter faux une réponse juste mais formulée autrement.
- Même avec `temperature=0`, les réponses de l'API ne sont pas parfaitement déterministes (d'où le pass^3).
