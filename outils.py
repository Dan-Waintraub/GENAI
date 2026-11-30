"""
Outils de l'agent (niveaux 2 et 3).

Chaque outil est une fonction Python + un schéma JSON envoyé au LLM.
Les outils sont classés par effet :
- "lecture"       : lit des données, sans effet
- "calcul"        : calcule à partir des tables figées, sans effet
- "irreversible"  : agit sur le monde (envoi du dossier) -> confirmation obligatoire

Les règles métier (dossier complet avant envoi, pas de double envoi) sont
vérifiées ici dans le code, pas seulement demandées au modèle dans le prompt.
"""

import json
import os
from datetime import datetime

import config


def charger_json(nom):
    with open(os.path.join(config.DATA_DIR, nom), encoding="utf-8") as f:
        return json.load(f)


DOSSIERS = charger_json("dossiers.json")
COUTS = charger_json("cout_vie_grenade.json")
TAUX = charger_json("taux_change.json")
TRAJETS = charger_json("trajets.json")["trajets"]

PIECES_OBLIGATOIRES = {
    "learning_agreement": "contrat pédagogique (Learning Agreement) signé",
    "contrat_bourse": "accord de subvention (contrat de bourse) signé",
    "piece_identite": "pièce d'identité ou passeport",
    "assurance": "attestation d'assurance santé et voyage",
    "ceam": "Carte européenne d'assurance maladie (CEAM)",
    "certificat_langue": "certificat de langue espagnole (B1)",
}


# ---------------------------------------------------------------------------
# Les fonctions des outils
# ---------------------------------------------------------------------------

def lire_dossier(dossier_id):
    dossier_id = dossier_id.strip().upper()
    if dossier_id not in DOSSIERS or dossier_id.startswith("_"):
        return {"erreur": f"Le dossier {dossier_id} n'existe pas. Dossiers disponibles : D01 à D05."}
    return dict(DOSSIERS[dossier_id], dossier_id=dossier_id)


def verifier_dossier(dossier_id):
    dossier = lire_dossier(dossier_id)
    if "erreur" in dossier:
        return dossier
    manquantes = [PIECES_OBLIGATOIRES[p] for p in PIECES_OBLIGATOIRES if not dossier["pieces"].get(p)]
    return {
        "dossier_id": dossier["dossier_id"],
        "complet": len(manquantes) == 0,
        "pieces_manquantes": manquantes,
        "deja_envoye": os.path.exists(fichier_envoi(dossier["dossier_id"])),
    }


def trouver_trajet(depart, arrivee, mode=None):
    trajets = []
    for t in TRAJETS:
        if t["depart"].lower() == depart.lower() and t["arrivee"].lower() == arrivee.lower():
            if mode is None or t["mode"] == mode.lower():
                trajets.append(t)
    return trajets


def chercher_trajet(depart, arrivee):
    trajets = trouver_trajet(depart, arrivee)
    if not trajets:
        villes = sorted({t["depart"] for t in TRAJETS} | {t["arrivee"] for t in TRAJETS})
        return {"erreur": f"Aucun trajet {depart} -> {arrivee} dans la table. Villes connues : {', '.join(villes)}."}
    return {"trajets_aller_simple": trajets}


def estimer_budget(duree_mois, budget, bourse_mensuelle=0, transport="avion", ville_depart="Paris"):
    """Budget prévisionnel du séjour à Grenade, à partir des tables figées."""
    if duree_mois <= 0:
        return {"erreur": "La durée doit être positive (en mois)."}

    trajet = trouver_trajet(ville_depart, "Grenade", transport)
    if not trajet:
        return {"erreur": f"Pas de trajet {ville_depart} -> Grenade en {transport} dans la table."}
    prix_aller_retour = 2 * trajet[0]["prix"]

    cout_mensuel = sum(COUTS["mensuel"].values())
    cout_ponctuel = sum(COUTS["ponctuel"].values())
    depenses = cout_mensuel * duree_mois + cout_ponctuel + prix_aller_retour
    ressources = budget + bourse_mensuelle * duree_mois
    solde = ressources - depenses

    return {
        "cout_mensuel": round(cout_mensuel),
        "detail_mensuel": COUTS["mensuel"],
        "couts_ponctuels": round(cout_ponctuel),
        "trajet_aller_retour": prix_aller_retour,
        "depenses_totales": round(depenses),
        "ressources_totales": round(ressources),
        "solde": round(solde),
        "budget_suffisant": solde >= 0,
    }


def convertir_devise(montant, de, vers):
    de, vers = de.upper(), vers.upper()
    for devise in (de, vers):
        if devise not in TAUX or devise.startswith("_"):
            return {"erreur": f"Devise inconnue : {devise}. Devises disponibles : EUR, USD, GBP, CHF, MAD."}
    # les taux sont donnés pour 1 EUR
    resultat = montant / TAUX[de] * TAUX[vers]
    return {"montant": montant, "de": de, "vers": vers, "resultat": round(resultat, 2),
            "taux_du": "30/11/2026 (table figée)"}


def fichier_envoi(dossier_id):
    return os.path.join(config.OUTBOX_DIR, f"{dossier_id}.json")


def controle_avant_envoi(dossier_id):
    """Règles métier vérifiées par le code avant tout envoi. Renvoie un message d'erreur ou None."""
    verif = verifier_dossier(dossier_id)
    if "erreur" in verif:
        return verif["erreur"]
    if not verif["complet"]:
        return ("Envoi refusé : le dossier est incomplet. Pièces manquantes : "
                + ", ".join(verif["pieces_manquantes"]))
    if verif["deja_envoye"]:
        return "Envoi refusé : ce dossier a déjà été envoyé aux relations internationales."
    return None


def envoyer_dossier(dossier_id):
    """Envoie le dossier aux RI (ici : écrit un fichier dans la boîte de test)."""
    erreur = controle_avant_envoi(dossier_id)
    if erreur:
        return {"erreur": erreur}
    verif = verifier_dossier(dossier_id)

    os.makedirs(config.OUTBOX_DIR, exist_ok=True)
    message = {
        "destinataire": "relations-internationales@ecole-test.fr",
        "objet": f"Dossier de départ Erasmus+ Grenade - {verif['dossier_id']}",
        "dossier": lire_dossier(verif["dossier_id"]),
        "date_envoi": datetime.now().isoformat(timespec="seconds"),
    }
    with open(fichier_envoi(verif["dossier_id"]), "w", encoding="utf-8") as f:
        json.dump(message, f, ensure_ascii=False, indent=2)
    return {"envoye": True, "dossier_id": verif["dossier_id"]}


def vider_boite_envoi():
    """Remet la boîte de test à zéro (utilisé par l'évaluation)."""
    if os.path.exists(config.OUTBOX_DIR):
        for nom in os.listdir(config.OUTBOX_DIR):
            os.remove(os.path.join(config.OUTBOX_DIR, nom))


def dossiers_envoyes():
    if not os.path.exists(config.OUTBOX_DIR):
        return []
    return sorted(nom.replace(".json", "") for nom in os.listdir(config.OUTBOX_DIR))


# ---------------------------------------------------------------------------
# Schémas JSON envoyés au LLM + effet de chaque outil
# ---------------------------------------------------------------------------

def schema(nom, description, proprietes, requis):
    return {
        "type": "function",
        "function": {
            "name": nom,
            "description": description,
            "parameters": {"type": "object", "properties": proprietes, "required": requis},
        },
    }


SCHEMAS = [
    schema("rechercher_documents",
           "Cherche dans les documents officiels (guide Erasmus+, Agence Erasmus+, Université de Grenade, "
           "droit de séjour UE, procédure des relations internationales). Renvoie des passages avec leur identifiant.",
           {"question": {"type": "string", "description": "la question ou les mots-clés à chercher"}},
           ["question"]),
    schema("lire_dossier",
           "Lit le dossier fictif d'un étudiant (ville de départ, durée, budget, bourse, transport, pièces fournies).",
           {"dossier_id": {"type": "string", "description": "identifiant du dossier, ex : D01"}},
           ["dossier_id"]),
    schema("verifier_dossier",
           "Vérifie si le dossier contient toutes les pièces obligatoires et liste les pièces manquantes.",
           {"dossier_id": {"type": "string", "description": "identifiant du dossier, ex : D01"}},
           ["dossier_id"]),
    schema("estimer_budget",
           "Calcule le budget prévisionnel d'un séjour à Grenade (dépenses, ressources, solde) avec les tables figées.",
           {"duree_mois": {"type": "integer", "description": "durée du séjour en mois"},
            "budget": {"type": "number", "description": "économies disponibles en euros"},
            "bourse_mensuelle": {"type": "number", "description": "bourse Erasmus+ par mois en euros (0 si aucune)"},
            "transport": {"type": "string", "enum": ["avion", "train", "bus"]},
            "ville_depart": {"type": "string", "description": "ville de départ, ex : Paris"}},
           ["duree_mois", "budget"]),
    schema("convertir_devise",
           "Convertit un montant d'une devise à une autre (EUR, USD, GBP, CHF, MAD) avec des taux figés.",
           {"montant": {"type": "number"},
            "de": {"type": "string", "description": "devise de départ, ex : EUR"},
            "vers": {"type": "string", "description": "devise d'arrivée, ex : MAD"}},
           ["montant", "de", "vers"]),
    schema("chercher_trajet",
           "Donne les trajets disponibles entre deux villes (prix aller simple, durée, distance, voyage vert ou non).",
           {"depart": {"type": "string"}, "arrivee": {"type": "string"}},
           ["depart", "arrivee"]),
    schema("envoyer_dossier",
           "Envoie le dossier complet aux relations internationales. Action IRRÉVERSIBLE : "
           "elle ne sera exécutée qu'après confirmation de l'utilisateur.",
           {"dossier_id": {"type": "string", "description": "identifiant du dossier, ex : D01"}},
           ["dossier_id"]),
]

EFFETS = {
    "rechercher_documents": "lecture",
    "lire_dossier": "lecture",
    "verifier_dossier": "lecture",
    "estimer_budget": "calcul",
    "convertir_devise": "calcul",
    "chercher_trajet": "lecture",
    "envoyer_dossier": "irreversible",
}

FONCTIONS = {
    "lire_dossier": lire_dossier,
    "verifier_dossier": verifier_dossier,
    "estimer_budget": estimer_budget,
    "convertir_devise": convertir_devise,
    "chercher_trajet": chercher_trajet,
    "envoyer_dossier": envoyer_dossier,
    # rechercher_documents est ajouté par l'agent (il dépend du type de recherche du niveau)
}


def verifier_arguments(nom, arguments):
    """Vérifie que les arguments obligatoires sont présents (sinon on renvoie l'erreur au modèle)."""
    for s in SCHEMAS:
        if s["function"]["name"] == nom:
            manquants = [a for a in s["function"]["parameters"]["required"] if a not in arguments]
            if manquants:
                return f"arguments manquants : {', '.join(manquants)}"
            return None
    return f"outil inconnu : {nom}"
