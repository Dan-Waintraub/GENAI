"""
Partie RAG : chargement du corpus, découpage, embeddings et recherche.

Choix du découpage : nos documents sont des fichiers markdown déjà organisés
en sections courtes ("## ..."), une section = une idée. On découpe donc par
section, ce qui permet de citer une source précise (document + section).
Une section trop longue est redécoupée par paragraphes.

Recherche :
- dense : similarité cosinus entre embeddings (mistral-embed, multilingue)
- bm25 : recherche par mots-clés (utile pour les noms exacts de formulaires)
- hybride : fusion des deux classements avec Reciprocal Rank Fusion (niveau 3)
"""

import glob
import json
import os
import re
import unicodedata

import numpy as np
from rank_bm25 import BM25Okapi

import config
import llm

TAILLE_MAX_CHUNK = 1200  # en caractères


# ---------------------------------------------------------------------------
# 1. Chargement et découpage du corpus
# ---------------------------------------------------------------------------

def lire_document(chemin):
    """Lit un fichier du corpus : un en-tête (titre, url, date) puis des sections '## '."""
    with open(chemin, encoding="utf-8") as f:
        contenu = f.read()

    # l'en-tête est entre deux lignes '---'
    _, entete, corps = contenu.split("---", 2)
    infos = {}
    for ligne in entete.strip().splitlines():
        cle, valeur = ligne.split(":", 1)
        infos[cle.strip()] = valeur.strip()

    sections = []
    for bloc in corps.split("\n## ")[1:]:
        lignes = bloc.strip().splitlines()
        titre_section = lignes[0].strip()
        texte = "\n".join(lignes[1:]).strip()
        sections.append((titre_section, texte))
    return infos, sections


def decouper_corpus():
    """Renvoie la liste des chunks du corpus (un dictionnaire par chunk)."""
    chunks = []
    for chemin in sorted(glob.glob(os.path.join(config.CORPUS_DIR, "*.md"))):
        doc = os.path.basename(chemin).replace(".md", "")
        infos, sections = lire_document(chemin)

        for num, (titre_section, texte) in enumerate(sections, start=1):
            # si la section est trop longue, on la coupe par paragraphes
            morceaux = [texte]
            if len(texte) > TAILLE_MAX_CHUNK:
                morceaux = [p for p in texte.split("\n\n") if p.strip()]

            for j, morceau in enumerate(morceaux, start=1):
                chunk_id = f"{doc}#{num}" if len(morceaux) == 1 else f"{doc}#{num}.{j}"
                chunks.append({
                    "id": chunk_id,
                    "doc": doc,
                    "titre": infos.get("titre", doc),
                    "section": titre_section,
                    "url": infos.get("url", ""),
                    "date_collecte": infos.get("date_collecte", ""),
                    "texte": morceau,
                })
    return chunks


def texte_a_indexer(chunk):
    # on ajoute le titre et la section : ça aide beaucoup la recherche
    return f"{chunk['titre']} - {chunk['section']}\n{chunk['texte']}"


# ---------------------------------------------------------------------------
# 2. Index : embeddings sauvegardés sur le disque
# ---------------------------------------------------------------------------

def index_a_jour():
    fichier = os.path.join(config.INDEX_DIR, "embeddings.npy")
    if not os.path.exists(fichier):
        return False
    date_index = os.path.getmtime(fichier)
    # si un document du corpus a été modifié après l'index, on reconstruit
    for chemin in glob.glob(os.path.join(config.CORPUS_DIR, "*.md")):
        if os.path.getmtime(chemin) > date_index:
            return False
    return True


def construire_index():
    chunks = decouper_corpus()
    print(f"Calcul des embeddings pour {len(chunks)} chunks ({config.EMBEDDING_MODEL})...")
    embeddings = llm.embed([texte_a_indexer(c) for c in chunks])
    os.makedirs(config.INDEX_DIR, exist_ok=True)
    np.save(os.path.join(config.INDEX_DIR, "embeddings.npy"), embeddings)
    with open(os.path.join(config.INDEX_DIR, "chunks.json"), "w", encoding="utf-8") as f:
        json.dump(chunks, f, ensure_ascii=False, indent=1)
    return chunks, embeddings


def charger_index():
    if not index_a_jour():
        return construire_index()
    embeddings = np.load(os.path.join(config.INDEX_DIR, "embeddings.npy"))
    with open(os.path.join(config.INDEX_DIR, "chunks.json"), encoding="utf-8") as f:
        chunks = json.load(f)
    return chunks, embeddings


# ---------------------------------------------------------------------------
# 3. Recherche
# ---------------------------------------------------------------------------

MOTS_VIDES = {"le", "la", "les", "de", "des", "du", "un", "une", "et", "en", "a", "au", "aux",
              "pour", "par", "sur", "dans", "est", "que", "qui", "quoi", "quel", "quelle",
              "quels", "quelles", "ce", "ces", "il", "elle", "je", "on", "ou", "se", "sa",
              "son", "ses", "mon", "ma", "mes", "pas", "ne", "y", "l", "d", "s", "faut",
              "combien", "comment", "est-ce"}


def tokeniser(texte):
    """Tokenisation simple pour BM25 : minuscules, sans accents, sans mots vides."""
    texte = unicodedata.normalize("NFD", texte.lower())
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    mots = re.findall(r"[a-z0-9]+", texte)
    return [m for m in mots if m not in MOTS_VIDES]


class Recherche:
    def __init__(self):
        self.chunks, self.embeddings = charger_index()
        # normalisation des vecteurs pour que le produit scalaire = similarité cosinus
        normes = np.linalg.norm(self.embeddings, axis=1, keepdims=True)
        self.embeddings = self.embeddings / normes
        self.bm25 = BM25Okapi([tokeniser(texte_a_indexer(c)) for c in self.chunks])

    def dense(self, question, k=config.TOP_K):
        q = llm.embed([question])[0]
        q = q / np.linalg.norm(q)
        scores = self.embeddings @ q
        meilleurs = np.argsort(-scores)[:k]
        return [dict(self.chunks[i], score=float(scores[i])) for i in meilleurs]

    def mots_cles(self, question, k=config.TOP_K):
        scores = self.bm25.get_scores(tokeniser(question))
        meilleurs = np.argsort(-scores)[:k]
        return [dict(self.chunks[i], score=float(scores[i])) for i in meilleurs]

    def hybride(self, question, k=config.TOP_K, k_rrf=60):
        """Reciprocal Rank Fusion : score = somme de 1 / (60 + rang) sur les deux classements."""
        n = len(self.chunks)
        resultats_dense = self.dense(question, k=n)
        resultats_bm25 = self.mots_cles(question, k=n)

        scores = {}
        for classement in (resultats_dense, resultats_bm25):
            for rang, chunk in enumerate(classement, start=1):
                scores[chunk["id"]] = scores.get(chunk["id"], 0) + 1 / (k_rrf + rang)

        par_id = {c["id"]: c for c in self.chunks}
        meilleurs = sorted(scores, key=scores.get, reverse=True)[:k]
        return [dict(par_id[i], score=scores[i]) for i in meilleurs]


def formater_passages(chunks):
    """Met les passages trouvés sous forme de texte pour le prompt, avec leur identifiant."""
    morceaux = []
    for c in chunks:
        morceaux.append(f"[{c['id']}] ({c['titre']} - {c['section']})\n{c['texte']}")
    return "\n\n".join(morceaux)


if __name__ == "__main__":
    # petit test rapide du découpage (ne demande pas de clé API)
    for c in decouper_corpus():
        print(c["id"], "|", c["section"], "|", len(c["texte"]), "caractères")
