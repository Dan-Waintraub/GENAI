"""
Appels au LLM et au modèle d'embeddings.
On passe par la librairie openai (l'API de Mistral est compatible).
"""

import time

import numpy as np
from openai import OpenAI, RateLimitError, APIConnectionError, InternalServerError

import config

_client = None


def get_client():
    global _client
    if _client is None:
        if not config.API_KEY:
            raise RuntimeError("Aucune clé API trouvée : copiez .env.example en .env et renseignez votre clé.")
        _client = OpenAI(api_key=config.API_KEY, base_url=config.BASE_URL)
    return _client


def _avec_reessais(fonction, *args, **kwargs):
    """Les offres gratuites limitent le nombre de requêtes par minute : on réessaie en attendant."""
    for essai in range(8):
        try:
            return fonction(*args, **kwargs)
        except (RateLimitError, APIConnectionError, InternalServerError) as e:
            attente = 5 * (essai + 1)
            print(f"  [API] {type(e).__name__}, nouvel essai dans {attente}s...")
            time.sleep(attente)
    # dernier essai, on laisse l'erreur remonter si ça échoue encore
    return fonction(*args, **kwargs)


def chat(messages, tools=None):
    """
    Envoie la conversation au LLM.
    Renvoie (message, nb_tokens) où message est l'objet renvoyé par l'API.
    """
    client = get_client()
    params = {"model": config.CHAT_MODEL, "messages": messages}
    if config.TEMPERATURE is not None:
        params["temperature"] = config.TEMPERATURE
    if config.REASONING_EFFORT is not None:
        params["reasoning_effort"] = config.REASONING_EFFORT
    if tools:
        params["tools"] = tools
    reponse = _avec_reessais(client.chat.completions.create, **params)
    nb_tokens = reponse.usage.total_tokens if reponse.usage else 0
    return reponse.choices[0].message, nb_tokens


def embed(textes):
    """Calcule les embeddings d'une liste de textes (par lots de 32)."""
    client = get_client()
    vecteurs = []
    for i in range(0, len(textes), 32):
        lot = textes[i:i + 32]
        reponse = _avec_reessais(client.embeddings.create, model=config.EMBEDDING_MODEL, input=lot)
        vecteurs.extend([d.embedding for d in reponse.data])
    return np.array(vecteurs, dtype=np.float32)
