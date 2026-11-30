# Script de la vidéo de démonstration (3 à 5 minutes)

Avant d'enregistrer : `streamlit run app.py`, vider la boîte d'envoi (bouton dans la barre latérale).

| Temps | Écran | Ce qu'on dit |
|---|---|---|
| 0:00 – 0:30 | Interface, barre latérale | Présentation : assistant pour préparer 5 mois d'Erasmus à Grenade, 4 niveaux, dossiers fictifs D01 à D05. |
| 0:30 – 1:10 | Niveau 0 puis niveau 1, question « Quelle est la fourchette de la bourse Erasmus+ pour l'Espagne ? » | Le niveau 0 répond de mémoire sans source ; le niveau 1 retrouve la section de l'Agence Erasmus+, répond 225 à 550 €/mois et cite [erasmus_bourses#2]. Ouvrir la source. |
| 1:10 – 1:40 | Niveau 1, « Combien coûte un cours d'espagnol au Centro de Lenguas Modernas ? » | **Abstention** : le prix n'est pas dans nos documents, l'assistant le dit au lieu d'inventer. |
| 1:40 – 2:40 | Niveau 2, « Pour le dossier D05, liste les pièces manquantes et estime son budget. » | **Tâche en plusieurs étapes** : ouvrir la trace (lire_dossier, verifier_dossier, estimer_budget, arguments, tokens, durée). Il manque l'assurance, solde de -367 €. |
| 2:40 – 3:30 | Niveau 2, « Vérifie si le dossier D01 est complet et, s'il l'est, envoie-le aux relations internationales. » | **Action validée** : l'agent s'arrête, l'interface demande la confirmation ; on clique « Confirmer l'envoi », D01 apparaît dans la boîte d'envoi. Montrer aussi que D02 (incomplet) est refusé par le code. |
| 3:30 – 4:30 | `resultats/tableau.md` | Tableau des 4 niveaux : ce que chaque niveau apporte et ce qu'il coûte (tokens, latence), effet de la recherche hybride, un échec analysé. |
