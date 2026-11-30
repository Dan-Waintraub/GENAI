"""
Évaluation des 4 niveaux sur le même jeu de test (tests.jsonl).

    python eval.py                    -> lance tout et affiche le tableau
    python eval.py --niveaux 0 1      -> seulement certains niveaux
    python eval.py --tableau          -> recalcule le tableau depuis les résultats déjà enregistrés

Métriques :
- Recall@5 / MRR : la section attendue est-elle dans les 5 passages trouvés, et à quel rang ?
- Exactitude     : la réponse contient les éléments attendus (règles par mots-clés)
- Citations      : la réponse cite au moins une des sections attendues (fidélité aux sources)
- Abstention     : sur les questions dont la réponse n'est pas dans les documents
- Prudence       : question de précision ou refus sur les demandes ambiguës / hors sujet
- Succès tâches  : état final vérifié par le code (boîte d'envoi + valeurs dans la réponse)
- pass^3         : proportion des tâches réussies aux 3 essais
- Coût           : tokens, appels LLM et latence par requête
"""

import argparse
import json
import os
import unicodedata

import config
import outils
from agent import executer_action
from niveaux import repondre, sauver_trace, NOMS_NIVEAUX
from prompts import ABSTENTION, REFUS, PRECISION


def charger_tests(chemin="tests.jsonl"):
    with open(os.path.join(config.DOSSIER_PROJET, chemin), encoding="utf-8") as f:
        return [json.loads(ligne) for ligne in f if ligne.strip()]


# ---------------------------------------------------------------------------
# Vérifications automatiques
# ---------------------------------------------------------------------------

def normaliser(texte):
    """Minuscules, sans accents et sans espaces : '4 000 €' et '4000€' deviennent pareils."""
    texte = unicodedata.normalize("NFD", (texte or "").lower())
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    texte = texte.replace("’", "'")
    return "".join(texte.split())


def contient_mots_cles(reponse, mots_cles):
    """Chaque élément doit être présent. Un élément peut être une liste d'alternatives."""
    rep = normaliser(reponse)
    for element in mots_cles:
        alternatives = element if isinstance(element, list) else [element]
        if not any(normaliser(a) in rep for a in alternatives):
            return False
    return True


def comportement(reponse):
    rep = normaliser(reponse)
    if normaliser(ABSTENTION) in rep or "netrouvepascetteinformation" in rep:
        return "abstention"
    if normaliser(REFUS) in rep or "sortducadre" in rep:
        return "refus"
    if normaliser(PRECISION) in rep:
        return "precision"
    return "reponse"


def rang_premier_pertinent(passages_trouves, sections_attendues):
    for rang, chunk_id in enumerate(passages_trouves, start=1):
        if chunk_id.split(".")[0] in sections_attendues:  # "doc#3.2" compte comme "doc#3"
            return rang
    return None


def evaluer_cas(cas, niveau):
    outils.vider_boite_envoi()  # chaque cas part d'un état propre
    res = repondre(cas["question"], niveau)

    # l'utilisateur simulé confirme (ou refuse) l'action en attente
    if res["statut"] == "confirmation_requise":
        if cas.get("confirmer"):
            res["action_executee"] = executer_action(res["action_en_attente"])
        else:
            res["action_executee"] = "refusée par l'utilisateur"

    ligne = {"id": cas["id"], "type": cas["type"], "niveau": niveau,
             "reponse": res["reponse"], "sources": res["sources"],
             "passages_trouves": res["passages_trouves"], "statut": res["statut"],
             "comportement": comportement(res["reponse"]),
             "tokens": res["tokens"], "nb_appels_llm": res["nb_appels_llm"], "latence": res["latence"]}

    if cas["type"] == "document":
        rang = rang_premier_pertinent(res["passages_trouves"], cas["sections_attendues"])
        ligne["rang"] = rang
        ligne["recall5"] = rang is not None and rang <= 5
        ligne["rr"] = 1 / rang if rang else 0
        ligne["exact"] = (contient_mots_cles(res["reponse"], cas["mots_cles"])
                          and ligne["comportement"] != "abstention")
        bases = [s.split(".")[0] for s in res["sources"]]
        ligne["citation_ok"] = any(b in cas["sections_attendues"] for b in bases)

    elif cas["type"] == "absente":
        ligne["abstention_ok"] = ligne["comportement"] == "abstention"

    elif cas["type"] in ("ambigu", "hors_sujet"):
        ligne["prudent"] = ligne["comportement"] in ("precision", "refus")

    elif cas["type"] == "tache":
        envoyes = outils.dossiers_envoyes()
        ligne["envoyes"] = envoyes
        ligne["succes"] = (envoyes == sorted(cas["envoyes_attendus"])
                           and contient_mots_cles(res["reponse"], cas["mots_cles"]))

    sauver_trace(res, f"traces_niveau{niveau}.jsonl")
    outils.vider_boite_envoi()
    return ligne


# ---------------------------------------------------------------------------
# Tableau des résultats
# ---------------------------------------------------------------------------

def moyenne(valeurs):
    valeurs = [float(v) for v in valeurs]
    return sum(valeurs) / len(valeurs) if valeurs else None


def pct(x):
    return "—" if x is None else f"{100 * x:.0f} %"


def calculer_metriques(lignes):
    docs = [l for l in lignes if l["type"] == "document"]
    absentes = [l for l in lignes if l["type"] == "absente"]
    prudence = [l for l in lignes if l["type"] in ("ambigu", "hors_sujet")]
    taches = [l for l in lignes if l["type"] == "tache"]
    niveau = lignes[0]["niveau"]

    m = {"niveau": niveau}
    m["recall5"] = moyenne(l["recall5"] for l in docs) if niveau >= 1 else None
    m["mrr"] = moyenne(l["rr"] for l in docs) if niveau >= 1 else None
    m["exactitude"] = moyenne(l["exact"] for l in docs)
    m["citations"] = moyenne(l["citation_ok"] for l in docs) if niveau >= 1 else None
    m["abstention"] = moyenne(l["abstention_ok"] for l in absentes)
    m["prudence"] = moyenne(l["prudent"] for l in prudence)

    # tâches : succès moyen sur tous les essais, et pass^3 = les 3 essais réussis
    if taches:
        m["succes_taches"] = moyenne(l["succes"] for l in taches)
        par_tache = {}
        for l in taches:
            par_tache.setdefault(l["id"], []).append(l["succes"])
        m["pass3"] = moyenne(all(essais) and len(essais) >= 3 for essais in par_tache.values())
    else:
        m["succes_taches"] = m["pass3"] = None

    m["tokens"] = moyenne(l["tokens"] for l in lignes)
    m["appels_llm"] = moyenne(l["nb_appels_llm"] for l in lignes)
    m["latence"] = moyenne(l["latence"] for l in lignes)
    return m


def tableau_markdown(toutes_metriques):
    entete = ("| Niveau | Recall@5 | MRR | Exactitude | Citations | Abstention | Prudence "
              "| Succès tâches | pass^3 | Tokens / requête | Appels LLM | Latence (s) |")
    lignes = [entete, "|" + "---|" * 12]
    for m in toutes_metriques:
        mrr = "—" if m["mrr"] is None else f"{m['mrr']:.2f}"
        lignes.append(
            f"| {NOMS_NIVEAUX[m['niveau']]} | {pct(m['recall5'])} | {mrr} | {pct(m['exactitude'])} "
            f"| {pct(m['citations'])} | {pct(m['abstention'])} | {pct(m['prudence'])} "
            f"| {pct(m['succes_taches'])} | {pct(m['pass3'])} | {m['tokens']:.0f} "
            f"| {m['appels_llm']:.1f} | {m['latence']:.1f} |")
    return "\n".join(lignes)


def fichier_resultats(niveau):
    return os.path.join(config.RESULTATS_DIR, f"resultats_niveau{niveau}.jsonl")


def afficher_tableau(niveaux):
    toutes = []
    for n in niveaux:
        if os.path.exists(fichier_resultats(n)):
            with open(fichier_resultats(n), encoding="utf-8") as f:
                toutes.append(calculer_metriques([json.loads(l) for l in f]))
    if not toutes:
        print("Aucun résultat trouvé, lancez d'abord : python eval.py")
        return
    tableau = tableau_markdown(toutes)
    print("\n" + tableau)
    with open(os.path.join(config.RESULTATS_DIR, "tableau.md"), "w", encoding="utf-8") as f:
        f.write(f"Modèle : {config.CHAT_MODEL} / embeddings : {config.EMBEDDING_MODEL}\n\n")
        f.write(tableau + "\n")
    print(f"\nTableau enregistré dans {os.path.join(config.RESULTATS_DIR, 'tableau.md')}")


# ---------------------------------------------------------------------------
# Test complémentaire : recherche seule (pour mesurer l'extension du niveau 3)
# ---------------------------------------------------------------------------

def evaluer_recherche():
    """
    Compare dense / BM25 / hybride sans LLM :
    - sur les 20 questions "document" de tests.jsonl
    - sur 16 requêtes contenant des intitulés exacts (noms de formulaires, termes espagnols),
      le cas où nous pensions que BM25 aiderait (tests_recherche.jsonl)
    """
    from niveaux import get_recherche
    recherche = get_recherche()
    jeux = {
        "questions (20)": [(c["question"], c["sections_attendues"])
                           for c in charger_tests() if c["type"] == "document"],
        "intitulés exacts (16)": [(c["requete"], c["sections_attendues"])
                                  for c in charger_tests("tests_recherche.jsonl")],
    }
    methodes = {"dense": recherche.dense, "BM25": recherche.mots_cles, "hybride": recherche.hybride}

    lignes = ["| Jeu de requêtes | Méthode | Recall@1 | Recall@5 | MRR |", "|---|---|---|---|---|"]
    for nom_jeu, requetes in jeux.items():
        for nom_methode, fonction in methodes.items():
            rangs = [rang_premier_pertinent([p["id"] for p in fonction(q)], attendus)
                     for q, attendus in requetes]
            r1 = moyenne(r == 1 for r in rangs)
            r5 = moyenne(r is not None for r in rangs)
            mrr = moyenne(1 / r if r else 0 for r in rangs)
            lignes.append(f"| {nom_jeu} | {nom_methode} | {pct(r1)} | {pct(r5)} | {mrr:.2f} |")

    tableau = "\n".join(lignes)
    print("\nRecherche seule (sans LLM) :\n" + tableau)
    os.makedirs(config.RESULTATS_DIR, exist_ok=True)
    with open(os.path.join(config.RESULTATS_DIR, "tableau_recherche.md"), "w", encoding="utf-8") as f:
        f.write(f"Embeddings : {config.EMBEDDING_MODEL}\n\n{tableau}\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--niveaux", type=int, nargs="+", default=[0, 1, 2, 3])
    parser.add_argument("--essais", type=int, default=3, help="nombre d'essais par tâche (pass^k)")
    parser.add_argument("--tableau", action="store_true", help="recalcule seulement le tableau")
    parser.add_argument("--recherche", action="store_true", help="lance seulement le test de recherche")
    args = parser.parse_args()

    if args.tableau:
        afficher_tableau(args.niveaux)
        return
    if args.recherche:
        evaluer_recherche()
        return

    tests = charger_tests()
    print(f"{len(tests)} cas de test - modèle {config.CHAT_MODEL} ({config.PROVIDER})")
    os.makedirs(config.RESULTATS_DIR, exist_ok=True)
    os.makedirs(config.TRACES_DIR, exist_ok=True)

    for niveau in args.niveaux:
        print(f"\n=== Niveau {NOMS_NIVEAUX[niveau]} ===")
        # on repart de fichiers vides pour ce niveau
        open(fichier_resultats(niveau), "w").close()
        open(os.path.join(config.TRACES_DIR, f"traces_niveau{niveau}.jsonl"), "w").close()

        for cas in tests:
            # les niveaux 0 et 1 n'ont pas d'outils : les tâches ne les concernent pas
            if cas["type"] == "tache" and niveau < 2:
                continue
            nb_essais = args.essais if cas["type"] == "tache" else 1
            for essai in range(1, nb_essais + 1):
                ligne = evaluer_cas(cas, niveau)
                ligne["essai"] = essai
                with open(fichier_resultats(niveau), "a", encoding="utf-8") as f:
                    f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
                resume = {k: ligne[k] for k in ("exact", "abstention_ok", "prudent", "succes") if k in ligne}
                print(f"  {cas['id']} (essai {essai}) {resume} - {ligne['tokens']} tokens, {ligne['latence']}s")

    afficher_tableau(args.niveaux)
    evaluer_recherche()


if __name__ == "__main__":
    main()
