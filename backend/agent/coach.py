# =============================================================================
# Fichier : backend/agent/coach.py
# Rôle    : Évalue un prompt généré et explique ses améliorations
#           (score indicatif + 3 avant/après commentés)
# =============================================================================
import json
from langchain_core.messages import HumanMessage, SystemMessage
from agent.nodes import llm, clean_json

LANG_LINES = {
    "fr": "Réponds en français.",
    "en": "Reply in English.",
    "ar": "أجب باللغة العربية.",
}

CRITERIA = ("clarte", "contexte", "contraintes", "format")


def _clamp(value, low=0, high=100):
    """Force une valeur entre low et high (0 si invalide)."""
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return low


def _text(value, limit=300):
    """Nettoie un texte renvoyé par le LLM et limite sa taille."""
    return str(value or "").strip()[:limit]


def explain_prompt(user_input: str, full_prompt: str, lang: str = "fr") -> dict:
    system = SystemMessage(content=f"""
Tu es un coach senior en prompt engineering.
{LANG_LINES.get(lang, LANG_LINES["fr"])}

Tu reçois : (1) l'idée brute d'un utilisateur, (2) le prompt généré à partir de cette idée.
Ta mission : ÉVALUER le prompt et expliquer ce qu'il apporte par rapport à l'idée brute.

RÈGLES :
- Tu n'exécutes JAMAIS la tâche décrite dans le prompt.
- Tu ne réécris pas le prompt.
- Tu n'inventes aucune amélioration absente du texte fourni.
- "avant" cite ou résume un passage VAGUE de l'idée brute.
- "apres" cite l'instruction correspondante dans le prompt.
- "pourquoi" explique en une phrase l'effet sur la réponse de l'IA.
- Donne exactement 3 améliorations.
- Le score est une estimation indicative entre 0 et 100.

Retourne UNIQUEMENT un JSON valide sur UNE SEULE LIGNE :
{{"score":0,"criteria":{{"clarte":0,"contexte":0,"contraintes":0,"format":0}},"improvements":[{{"avant":"...","apres":"...","pourquoi":"..."}}]}}
""")
    human = HumanMessage(content=f"IDÉE BRUTE :\n{user_input}\n\nPROMPT GÉNÉRÉ :\n{full_prompt}")

    raw = llm.invoke([system, human]).content.strip()

    # Le modèle ajoute parfois du texte autour du JSON : on isole { ... }
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("Réponse du coach sans JSON.")
    data = json.loads(clean_json(raw[start:end + 1]))

    criteria = data.get("criteria") or {}
    improvements = []
    for item in (data.get("improvements") or [])[:3]:
        if isinstance(item, dict):
            improvements.append({
                "avant": _text(item.get("avant")),
                "apres": _text(item.get("apres")),
                "pourquoi": _text(item.get("pourquoi")),
            })

    return {
        "score": _clamp(data.get("score")),
        "criteria": {k: _clamp(criteria.get(k)) for k in CRITERIA},
        "improvements": improvements,
    }
