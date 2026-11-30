"""
Interface Streamlit de l'assistant Erasmus+ Grenade.
Lancement :  streamlit run app.py
"""

import streamlit as st

import outils
from agent import executer_action
from niveaux import repondre, sauver_trace, get_passage, NOMS_NIVEAUX

st.set_page_config(page_title="Assistant Erasmus+ Grenade", layout="wide")

DESCRIPTIONS = {
    0: "Le LLM répond seul, sans documents ni outils (référence).",
    1: "Recherche dense dans les documents, réponse avec sources, abstention si rien n'est trouvé.",
    2: "Agent avec outils (documents, dossiers, budget, trajets, devises, envoi du dossier).",
    3: "Agent dont la recherche est hybride (dense + BM25).",
}

# ---------------- Barre latérale ----------------
st.sidebar.title("Paramètres")
niveau = st.sidebar.radio("Niveau", [0, 1, 2, 3], index=2, format_func=lambda n: NOMS_NIVEAUX[n])
st.sidebar.caption(DESCRIPTIONS[niveau])

st.sidebar.divider()
st.sidebar.subheader("Dossiers fictifs")
for dossier_id in ["D01", "D02", "D03", "D04", "D05"]:
    verif = outils.verifier_dossier(dossier_id)
    etat = "complet" if verif["complet"] else f"{len(verif['pieces_manquantes'])} pièce(s) manquante(s)"
    st.sidebar.write(f"**{dossier_id}** : {etat}")

st.sidebar.subheader("Boîte d'envoi (test)")
envoyes = outils.dossiers_envoyes()
st.sidebar.write(", ".join(envoyes) if envoyes else "aucun dossier envoyé")
if st.sidebar.button("Vider la boîte d'envoi"):
    outils.vider_boite_envoi()
    st.rerun()

# ---------------- Zone principale ----------------
st.title("Préparer son Erasmus+ à Grenade")
st.caption("Assistant qui lit (RAG), agit (outils) et se mesure - projet IA générative 2026")

exemples = [
    "",
    "Quelle est la fourchette de la bourse Erasmus+ pour l'Espagne ?",
    "Combien coûte un cours d'espagnol au Centro de Lenguas Modernas ?",
    "Pour le dossier D05, liste les pièces manquantes et estime son budget.",
    "Vérifie si le dossier D01 est complet et, s'il l'est, envoie-le aux relations internationales.",
]
exemple = st.selectbox("Exemples de questions", exemples)
question = st.text_area("Votre question", value=exemple, height=80)

if st.button("Envoyer", type="primary") and question.strip():
    with st.spinner("Réflexion en cours..."):
        try:
            res = repondre(question.strip(), niveau)
        except Exception as e:
            st.error(f"Erreur : {e}")
            st.stop()
    sauver_trace(res)
    st.session_state["resultat"] = res

res = st.session_state.get("resultat")
if res:
    st.subheader(f"Réponse - niveau {NOMS_NIVEAUX[res['niveau']]}")
    st.markdown(res["reponse"])

    # confirmation des actions irréversibles
    if res["statut"] == "confirmation_requise":
        action = res["action_en_attente"]
        st.warning(f"Action irréversible en attente : **{action['outil']}** {action['arguments']}")
        col1, col2 = st.columns(2)
        if col1.button("Confirmer l'envoi"):
            resultat = executer_action(action)
            res["statut"] = "termine"
            res["action_executee"] = resultat
            res["etapes"].append({"type": "confirmation", "decision": "confirmée", "resultat": resultat})
            sauver_trace(res)
            st.rerun()
        if col2.button("Annuler"):
            res["statut"] = "termine"
            res["action_executee"] = "refusée par l'utilisateur"
            res["etapes"].append({"type": "confirmation", "decision": "annulée"})
            sauver_trace(res)
            st.rerun()

    if res.get("action_executee"):
        if isinstance(res["action_executee"], dict) and res["action_executee"].get("envoye"):
            st.success(f"Dossier {res['action_executee']['dossier_id']} envoyé aux relations internationales (boîte de test).")
        else:
            st.info(f"Action : {res['action_executee']}")

    # coûts
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Tokens", res["tokens"])
    c2.metric("Appels LLM", res["nb_appels_llm"])
    c3.metric("Latence", f"{res['latence']} s")
    c4.metric("Statut", res["statut"])

    # sources citées
    if res["sources"]:
        st.subheader("Sources citées")
        for chunk_id in res["sources"]:
            passage = get_passage(chunk_id)
            if passage is None:
                st.write(f"- {chunk_id} (identifiant inconnu)")
                continue
            with st.expander(f"[{chunk_id}] {passage['titre']} - {passage['section']}"):
                st.write(passage["texte"])
                st.caption(f"Source : {passage['url']} (collecté le {passage['date_collecte']})")
    elif res["niveau"] >= 1:
        st.caption("Aucune source citée.")

    with st.expander("Trace de l'exécution (étapes, outils, arguments, tokens, durée)"):
        if res["passages_trouves"]:
            st.write("Passages trouvés par la première recherche :", res["passages_trouves"])
        st.json(res["etapes"])
