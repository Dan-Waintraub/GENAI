# Préparer son Erasmus+ à Grenade — un assistant qui lit, agit et se mesure

Mineur IA générative 2026 · Parcours Texte · Ronald DONFACK et Dan WAINTRAUB · Dépôt : github.com/Dan-Waintraub/GENAI

## 1. Cas d'usage et question étudiée

Un étudiant prépare un séjour de 5 mois à l'Université de Grenade (UGR) avec environ 4 000 €. Il a besoin
de réponses fiables sur Erasmus+ et l'UGR (bourse, dates, démarches), d'un budget prévisionnel, de savoir
quelles pièces manquent à son dossier et, si le dossier est complet, de l'envoyer aux relations
internationales (RI). Question étudiée : **quand l'accès à des documents, puis à des outils, améliore-t-il
assez la réponse pour justifier son coût ?** Les 4 niveaux sont comparés sur les mêmes 40 cas.

## 2. Architecture

```
question ─► repondre(question, niveau)           (niveaux.py, utilisé par app.py et eval.py)
   0 · LLM seul ......... prompt soigné, ni documents ni outils
   1 · RAG .............. recherche dense top-5 ─► LLM (cite [doc#section] ou s'abstient)
   2 · Agent ............ boucle maison LLM ⇄ 7 outils (recherche dense)          (agent.py)
   3 · Agent + hybride .. même agent, recherche dense + BM25 fusionnées par RRF
sortie : réponse, sources, étapes, tokens, latence ─► Streamlit / eval.py / traces JSONL
```

- **Modèles** : `gpt-6-luna` (clé fournie par l'enseignant), `text-embedding-3-small`. Le code accepte aussi
  Mistral et Gemini via `.env` (API compatibles OpenAI).
- **Corpus** : 7 documents, 41 sections, reformulés depuis les pages officielles (guide Erasmus+, Agence
  Erasmus+ France, UGR, L'Europe est à vous) avec URL et date de collecte, plus une procédure RI fictive.
- **Découpage** : une section = un chunk (115 à 600 caractères, une idée par section), ce qui permet de citer
  une source précise ; une section de plus de 1 200 caractères serait redécoupée par paragraphes.
- **Agent** : boucle écrite sans framework, bornée à 6 étapes et 15 000 tokens ; arguments validés selon le
  schéma JSON ; erreurs d'outils renvoyées au modèle.
- **Outils classés par effet** : lecture (`rechercher_documents`, `lire_dossier`, `verifier_dossier`,
  `chercher_trajet`), calcul sur tables figées (`estimer_budget`, `convertir_devise`), irréversible
  (`envoyer_dossier`).
- **Contrôle des actions** : l'agent ne peut jamais exécuter `envoyer_dossier`. Le code vérifie les règles
  métier (6 pièces obligatoires, pas de double envoi) ; si elles passent, la boucle s'arrête avec le statut
  `confirmation_requise` et seul l'utilisateur (bouton de l'interface) déclenche l'envoi.

## 3. Protocole d'évaluation

`tests.jsonl` : 20 questions documentées, 5 sans réponse dans le corpus, 10 tâches en plusieurs étapes,
5 demandes ambiguës ou hors sujet. Tout est vérifié par du code (`python eval.py`) :
Recall@5 et MRR sur la première recherche ; **exactitude** par mots-clés normalisés (règles plutôt que juge
LLM : gratuit et reproductible) ; **citations** = au moins une section attendue citée ; **abstention** et
**prudence** = phrases fixées dans les prompts ; **tâches** = état de la boîte d'envoi + valeurs attendues
calculées sur les tables figées, 3 essais par tâche (**pass^3**) ; **coût** = tokens, appels LLM, latence.

## 4. Résultats

| Niveau | Recall@5 | MRR | Exactitude | Citations | Abstention | Prudence | Succès tâches | pass^3 | Tokens / req. | Appels LLM | Latence |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 · LLM seul | — | — | 50 % | — | 80 % | 100 % | — | — | 218 | 1,0 | 1,0 s |
| 1 · RAG | 100 % | 0,95 | 100 % | 100 % | 100 % | 100 % | — | — | 829 | 1,0 | 1,3 s |
| 2 · Agent | 100 % | 0,95 | 100 % | 100 % | 100 % | 80 % | 100 % | 100 % | 2 606 | 2,2 | 2,8 s |
| 3 · Agent + hybride | 100 % | 0,93 | 100 % | 100 % | 100 % | 80 % | 100 % | 100 % | 2 533 | 2,1 | 2,7 s |

**Ce que chaque niveau apporte.** Le **RAG** est le gain le plus net : l'exactitude passe de 50 % à 100 % et
chaque réponse cite sa source, pour 3,8 fois plus de tokens. Sans documents, le LLM répond juste à 10
questions sur 20, s'abstient sur 7 et se trompe ou demande une précision sur les autres. L'**agent** ne fait
pas mieux que le RAG sur les questions, mais il est le seul à traiter les 10 tâches (budget, dossiers,
trajets, envoi) : 100 % de succès et pass^3 = 100 % sur 30 essais. Il coûte 3,1 fois les tokens du RAG
(jusqu'à 5 422 tokens et 4 appels LLM pour une tâche) et double la latence. Il n'a jamais envoyé un dossier
incomplet ni sans confirmation.

**Extension : recherche hybride.** Sur le jeu principal, le niveau 3 n'apporte rien (MRR 0,93 contre 0,95) :
les 20 questions sont formulées en langage courant et la recherche dense les trouve déjà toutes dans le
top-5. Notre hypothèse de départ portait sur les **intitulés exacts** (formulaires, termes espagnols) ; nous
l'avons mesurée avec un test complémentaire de recherche seule (`tests_recherche.jsonl`, 16 requêtes) :

| Requêtes | Dense R@1 / MRR | BM25 R@1 / MRR | Hybride R@1 / MRR |
|---|---|---|---|
| 20 questions du jeu principal | 90 % / 0,95 | 90 % / 0,95 | **95 % / 0,97** |
| 16 intitulés exacts | 81 % / 0,90 | **100 % / 1,00** | **100 % / 1,00** |

L'hybride corrige les 3 échecs de la recherche dense sur les intitulés sans dégrader les questions :
**l'extension se justifie pour les requêtes par mots exacts**, pour un coût quasi nul (BM25 est local).
Elle ne change pas le résultat final de l'agent sur notre jeu, déjà au plafond.

## 5. Analyse de 5 échecs

1. **Réponse plausible mais fausse (niveau 0, Q14).** « Combien coûte une chambre en colocation ? » : le LLM
   répond « entre 250 et 400 € » alors que l'UGR indique 300 à 350 €. Sans source, l'étudiant ne peut pas
   vérifier : c'est exactement ce que le RAG corrige.
2. **Abstention manquée (niveau 0, A01).** Pour le prix des cours du CLM, absent du corpus, le LLM demande
   « pour quel cours ou semestre ? » au lieu de dire qu'il ne sait pas : il laisse croire qu'il connaît les
   tarifs.
3. **Faux négatif de notre métrique (niveau 0, Q03).** La réponse « groupe de pays 2 » est juste mais le
   mot-clé attendu est « groupe 2 » : la règle la compte fausse. L'exactitude réelle du niveau 0 est donc de
   55 % ; les mots-clés devraient accepter plus de formulations.
4. **Demande ambiguë traitée comme une question (niveaux 2 et 3, H03).** « C'est quand la date limite ? » :
   l'agent cherche et donne les deux dates (15 mai et 31 octobre) avec leur source au lieu de demander
   laquelle. La réponse est utile, mais elle n'est pas prudente au sens du protocole : notre cas « ambigu »
   ne l'est pas assez dans un corpus qui n'a que deux dates limites.
5. **Sections voisines confondues par la recherche dense (Q01, R16).** Pour « durée minimale et maximale »,
   la section « durée totale par cycle » passe devant « durée d'une mobilité » (rang 2) ; pour « EOI
   certificat académique », le sigle n'est pas compris par les embeddings (rang 3). BM25 retrouve le second
   au rang 1 ; le premier n'a pas d'effet sur la réponse grâce au top-5.

## 6. Limites et coût

- Corpus petit (41 sections) : la recherche est facile et les niveaux 1 à 3 sont au plafond ; il faudrait
  un corpus plus grand et des questions plus difficiles pour départager les niveaux 2 et 3.
- Exactitude par mots-clés : simple et reproductible, mais elle produit des faux négatifs (échec 3).
- Tarifs de trajets, taux de change et une partie du coût de la vie sont des valeurs figées indicatives ;
  dossiers fictifs ; l'envoi écrit seulement un fichier dans une boîte de test.
- Coût mesuré sur la même machine : un appel de l'agent coûte environ 12 fois les tokens du LLM seul et
  3 fois ceux du RAG ; pour une simple question documentaire, le **RAG est le meilleur compromis**, et
  l'agent ne se justifie que lorsqu'il faut calculer ou agir.
