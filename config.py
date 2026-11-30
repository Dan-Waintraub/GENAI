"""
Configuration du projet (même principe que dans le TP RAG : on choisit le
fournisseur selon la clé présente dans le fichier .env).
"""

import os

from dotenv import load_dotenv

load_dotenv()

# Fournisseur : "mistral", "openai" ou "gemini", détecté selon la clé présente dans .env
PROVIDER = os.getenv("LLM_PROVIDER")
if not PROVIDER:
    if os.getenv("OPENAI_API_KEY"):
        PROVIDER = "openai"
    elif os.getenv("GEMINI_API_KEY"):
        PROVIDER = "gemini"
    else:
        PROVIDER = "mistral"
PROVIDER = PROVIDER.strip().lower()

# Mistral et Gemini proposent une API compatible OpenAI, donc on utilise la même librairie pour les trois
DEFAULTS = {
    "gemini": {  # offre gratuite de Google AI Studio (sans carte bancaire)
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "api_key": os.getenv("GEMINI_API_KEY"),
        "chat": "gemini-2.5-flash",
        "embedding": "gemini-embedding-001",
        "temperature": 0,
    },
    "mistral": {
        "base_url": "https://api.mistral.ai/v1",
        "api_key": os.getenv("MISTRAL_API_KEY"),
        "chat": "mistral-small-latest",
        "embedding": "mistral-embed",
        "temperature": 0,
    },
    "openai": {
        "base_url": None,
        "api_key": os.getenv("OPENAI_API_KEY"),
        "chat": "gpt-6-luna",
        "embedding": "text-embedding-3-small",
        "temperature": None,  # ce modèle n'accepte que la température par défaut
        # obligatoire pour utiliser des outils avec ce modèle ; on le met à tous les niveaux pour comparer à réglage égal
        "reasoning_effort": "none",
    },
}

if PROVIDER not in DEFAULTS:
    raise ValueError(f"LLM_PROVIDER inconnu : {PROVIDER} (attendu : mistral, openai ou gemini)")

BASE_URL = DEFAULTS[PROVIDER]["base_url"]
API_KEY = DEFAULTS[PROVIDER]["api_key"]
CHAT_MODEL = os.getenv("CHAT_MODEL", DEFAULTS[PROVIDER]["chat"])
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", DEFAULTS[PROVIDER]["embedding"])
TEMPERATURE = DEFAULTS[PROVIDER]["temperature"]
REASONING_EFFORT = DEFAULTS[PROVIDER].get("reasoning_effort")

# Dossiers du projet
DOSSIER_PROJET = os.path.dirname(os.path.abspath(__file__))
CORPUS_DIR = os.path.join(DOSSIER_PROJET, "corpus")
DATA_DIR = os.path.join(DOSSIER_PROJET, "data")
# un index par fournisseur : les embeddings de deux modèles différents ne sont pas compatibles
INDEX_DIR = os.path.join(DOSSIER_PROJET, "index", PROVIDER)
OUTBOX_DIR = os.path.join(DOSSIER_PROJET, "boite_envoi")  # boîte de test pour l'envoi des dossiers
TRACES_DIR = os.path.join(DOSSIER_PROJET, "traces")
RESULTATS_DIR = os.path.join(DOSSIER_PROJET, "resultats")

# Paramètres de la recherche
TOP_K = 5

# Limites de l'agent (boucle bornée)
MAX_ETAPES = 6
MAX_TOKENS_AGENT = 15000
