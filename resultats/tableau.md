Modèle : gpt-6-luna / embeddings : text-embedding-3-small

| Niveau | Recall@5 | MRR | Exactitude | Citations | Abstention | Prudence | Succès tâches | pass^3 | Tokens / requête | Appels LLM | Latence (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 · LLM seul | — | — | 50 % | — | 80 % | 100 % | — | — | 218 | 1.0 | 1.0 |
| 1 · RAG | 100 % | 0.95 | 100 % | 100 % | 100 % | 100 % | — | — | 829 | 1.0 | 1.3 |
| 2 · Agent | 100 % | 0.95 | 100 % | 100 % | 100 % | 80 % | 100 % | 100 % | 2606 | 2.2 | 2.8 |
| 3 · Agent + recherche hybride | 100 % | 0.93 | 100 % | 100 % | 100 % | 80 % | 100 % | 100 % | 2533 | 2.1 | 2.7 |
