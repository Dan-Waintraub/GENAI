"""
Les 4 niveaux de l'assistant, appelés de la même façon par l'interface et par eval.py :

    repondre(question, niveau) -> dictionnaire (réponse, sources, étapes, tokens, latence...)

0 : LLM seul (prompt soigné, ni documents ni outils) -> référence à battre
1 : RAG (recherche dense top-5 + réponse qui cite ses sources)
2 : agent outillé (boucle maison, recherche dense)
3 : extension = agent + recherche hybride dense + BM25
"""

import json
import os
import time

import config
import llm
import rag
from agent import lancer_agent, nouveau_resultat, extraire_citations
from prompts import PROMPT_NIVEAU_0, PROMPT_NIVEAU_1

NOMS_NIVEAUX = {
    0: "0 · LLM seul",
    1: "1 · RAG",
    2: "2 · Agent",
    3: "3 · Agent + recherche hybride",
}

_recherche = None


def get_recherche():
    # on charge l'index une seule fois
    global _recherche
    if _recherche is None:
        _recherche = rag.Recherche()
    return _recherche


def niveau_0(question):
    res = nouveau_resultat(0, question)
    messages = [{"role": "system", "content": PROMPT_NIVEAU_0},
                {"role": "user", "content": question}]
    msg, nb_tokens = llm.chat(messages)
    res["reponse"] = msg.content or ""
    res["tokens"] = nb_tokens
    res["nb_appels_llm"] = 1
    res["etapes"].append({"etape": 1, "type": "llm", "tokens": nb_tokens})
    return res


def niveau_1(question):
    res = nouveau_resultat(1, question)
    t0 = time.time()
    passages = get_recherche().dense(question)
    res["passages_trouves"] = [p["id"] for p in passages]
    res["etapes"].append({"etape": 1, "type": "recherche", "methode": "dense",
                          "resultats": res["passages_trouves"], "duree": round(time.time() - t0, 2)})

    prompt = PROMPT_NIVEAU_1.format(passages=rag.formater_passages(passages))
    messages = [{"role": "system", "content": prompt},
                {"role": "user", "content": question}]
    msg, nb_tokens = llm.chat(messages)
    res["reponse"] = msg.content or ""
    res["sources"] = extraire_citations(res["reponse"])
    res["tokens"] = nb_tokens
    res["nb_appels_llm"] = 1
    res["etapes"].append({"etape": 2, "type": "llm", "tokens": nb_tokens})
    return res


def repondre(question, niveau):
    debut = time.time()
    if niveau == 0:
        res = niveau_0(question)
    elif niveau == 1:
        res = niveau_1(question)
    elif niveau == 2:
        res = lancer_agent(question, get_recherche().dense, niveau=2)
    elif niveau == 3:
        res = lancer_agent(question, get_recherche().hybride, niveau=3)
    else:
        raise ValueError("Le niveau doit être 0, 1, 2 ou 3")
    res["latence"] = round(time.time() - debut, 2)
    return res


def get_passage(chunk_id):
    """Pour afficher le texte d'une source dans l'interface."""
    for c in get_recherche().chunks:
        if c["id"] == chunk_id:
            return c
    return None


def sauver_trace(res, nom_fichier="traces_app.jsonl"):
    """Ajoute une exécution au fichier de traces (format JSONL : une ligne = une exécution)."""
    os.makedirs(config.TRACES_DIR, exist_ok=True)
    with open(os.path.join(config.TRACES_DIR, nom_fichier), "a", encoding="utf-8") as f:
        f.write(json.dumps(res, ensure_ascii=False) + "\n")
