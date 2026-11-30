"""
Boucle de l'agent, écrite sans framework (composant "fait main" demandé par le sujet).

Principe (ReAct simplifié, comme vu en cours) :
1. on envoie la conversation + les schémas des outils au LLM
2. s'il demande des outils, on les exécute et on lui renvoie les résultats
3. on recommence jusqu'à une réponse finale, ou jusqu'aux limites (étapes / tokens)

Les actions irréversibles ne sont JAMAIS exécutées dans la boucle : on vérifie
les règles métier, puis on s'arrête et on demande la confirmation à l'utilisateur.
"""

import json
import re
import time

import config
import llm
import outils
import rag
from prompts import PROMPT_AGENT


def nouveau_resultat(niveau, question):
    """Structure commune à tous les niveaux (elle sert aussi de trace)."""
    return {
        "niveau": niveau,
        "question": question,
        "reponse": "",
        "sources": [],            # identifiants cités dans la réponse
        "passages_trouves": [],   # résultat de la première recherche (pour Recall@5 et MRR)
        "statut": "termine",
        "action_en_attente": None,
        "etapes": [],
        "nb_appels_llm": 0,
        "tokens": 0,
        "latence": 0.0,
    }


def message_assistant(msg):
    """Convertit le message renvoyé par l'API en dictionnaire pour l'historique."""
    return {
        "role": "assistant",
        "content": msg.content or "",
        "tool_calls": [
            {"id": c.id, "type": "function",
             "function": {"name": c.function.name, "arguments": c.function.arguments}}
            for c in msg.tool_calls
        ],
    }


def message_outil(appel, contenu):
    message = {"role": "tool", "tool_call_id": appel.id, "content": contenu}
    if config.PROVIDER == "mistral":
        message["name"] = appel.function.name  # Mistral demande le nom de l'outil
    return message


def lancer_agent(question, fonction_recherche, niveau=2):
    """
    fonction_recherche : la recherche utilisée par l'outil rechercher_documents
    (dense au niveau 2, hybride au niveau 3).
    """
    res = nouveau_resultat(niveau, question)
    debut = time.time()
    passages_vus = []

    messages = [
        {"role": "system", "content": PROMPT_AGENT},
        {"role": "user", "content": question},
    ]

    for etape in range(1, config.MAX_ETAPES + 1):
        t0 = time.time()
        msg, nb_tokens = llm.chat(messages, tools=outils.SCHEMAS)
        res["tokens"] += nb_tokens
        res["nb_appels_llm"] += 1
        res["etapes"].append({"etape": etape, "type": "llm", "tokens": nb_tokens,
                              "duree": round(time.time() - t0, 2),
                              "outils_demandes": [c.function.name for c in (msg.tool_calls or [])]})

        # pas d'appel d'outil -> c'est la réponse finale
        if not msg.tool_calls:
            res["reponse"] = msg.content or ""
            break

        messages.append(message_assistant(msg))

        for appel in msg.tool_calls:
            nom = appel.function.name
            t0 = time.time()
            try:
                arguments = json.loads(appel.function.arguments or "{}")
            except json.JSONDecodeError:
                arguments = None

            # --- validation des arguments : les erreurs sont renvoyées au modèle ---
            if arguments is None:
                resultat = {"erreur": "arguments JSON invalides"}
            elif outils.verifier_arguments(nom, arguments):
                resultat = {"erreur": outils.verifier_arguments(nom, arguments)}

            # --- action irréversible : règles métier puis confirmation ---
            elif outils.EFFETS[nom] == "irreversible":
                erreur = outils.controle_avant_envoi(arguments["dossier_id"])
                if erreur:
                    resultat = {"erreur": erreur}
                else:
                    res["statut"] = "confirmation_requise"
                    res["action_en_attente"] = {"outil": nom, "arguments": arguments}
                    res["reponse"] = ((msg.content or "").strip() + "\n\n"
                                      f"Le dossier {arguments['dossier_id'].upper()} est complet. "
                                      "Confirmez-vous son envoi définitif aux relations internationales ?").strip()
                    res["etapes"].append({"etape": etape, "type": "outil", "outil": nom,
                                          "effet": "irreversible", "arguments": arguments,
                                          "resultat": "en attente de confirmation de l'utilisateur"})
                    break

            # --- outils sans effet ---
            elif nom == "rechercher_documents":
                passages = fonction_recherche(arguments["question"])
                ids = [p["id"] for p in passages]
                if not res["passages_trouves"]:
                    res["passages_trouves"] = ids
                passages_vus += ids
                resultat = rag.formater_passages(passages)
            else:
                try:
                    resultat = outils.FONCTIONS[nom](**arguments)
                except Exception as e:  # mauvais type d'argument par exemple
                    resultat = {"erreur": f"{type(e).__name__} : {e}"}

            contenu = resultat if isinstance(resultat, str) else json.dumps(resultat, ensure_ascii=False)
            messages.append(message_outil(appel, contenu))
            res["etapes"].append({"etape": etape, "type": "outil", "outil": nom,
                                  "effet": outils.EFFETS.get(nom, "?"), "arguments": arguments,
                                  "resultat": contenu[:500], "duree": round(time.time() - t0, 2)})

        if res["statut"] == "confirmation_requise":
            break

        # limite de tokens
        if res["tokens"] > config.MAX_TOKENS_AGENT:
            res["statut"] = "limite_atteinte"
            res["reponse"] = "Je n'ai pas pu terminer : la limite de tokens de l'agent est atteinte."
            break
    else:
        # on sort de la boucle for sans break : trop d'étapes
        res["statut"] = "limite_atteinte"
        res["reponse"] = "Je n'ai pas pu terminer : le nombre maximum d'étapes est atteint."

    res["sources"] = extraire_citations(res["reponse"])
    res["latence"] = round(time.time() - debut, 2)
    return res


def executer_action(action):
    """Exécute une action confirmée par l'utilisateur (appelée par l'interface ou l'évaluation)."""
    fonction = outils.FONCTIONS[action["outil"]]
    return fonction(**action["arguments"])


def extraire_citations(texte):
    """Récupère les identifiants cités, ex : [erasmus_bourses#2] -> erasmus_bourses#2
    (marche aussi quand le modèle en met plusieurs dans les mêmes crochets)"""
    ids = re.findall(r"[a-z_]+#\d+(?:\.\d+)?", texte or "")
    return list(dict.fromkeys(ids))  # sans doublons, dans l'ordre
