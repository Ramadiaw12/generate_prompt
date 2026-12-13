import logging
# =============================================================================
# Fichier : backend/main.py
# Rôle    : Point d'entrée FastAPI
#           - Génération de prompts (Free + Pro)
#           - Optimisation de prompts (Pro uniquement)
# Auteur  : DIAWANE Ramatoulaye
# =============================================================================

from dotenv import load_dotenv
load_dotenv("../.env")

import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel
from pydantic import Field
from sqlalchemy.orm import Session
from typing import List, Optional

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from agent.graph import build_graph
from agent.nodes import optimize_prompt
# On appelle optimize_prompt directement — pas via le graph génération
# car c'est un pipeline séparé

from auth.router import router as auth_router, get_current_user
from db.database import get_db, create_tables
from models.schemas import PromptHistory, User

# Rate Limiter 
limiter = Limiter(key_func=get_remote_address)

# Lifespan 
graph = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global graph
    create_tables()
    graph = build_graph()
    print("Tables PostgreSQL créées / vérifiées.")
    print("Agent graph compilé et prêt.")
    yield
    print("Arrêt du serveur.")

#  App 
app = FastAPI(
    title="PromptCraft API",
    description="Génère et optimise des prompts via un pipeline LangGraph.",
    version="3.0.0",
    lifespan=lifespan,
)

app.add_middleware(SessionMiddleware, secret_key=os.getenv("SECRET_KEY", "changez-moi"))
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "https://getpromptcraft.org",
        "https://www.getpromptcraft.org",
        "https://promptcraft.today",
        "https://prompt-craft26.netlify.app",
        "http://localhost:5173",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.include_router(auth_router)

#  Schémas 

class PromptRequest(BaseModel):
    """Données pour générer un prompt."""
    user_input: str = Field(..., max_length=2000)
    mode: Optional[str] = "complet"   # concis | complet | expert
    lang: Optional[str] = "fr"        # fr | en | ar
    target:  Optional[str] = ""        # chatgpt | claude | gemini | deepseek

class PromptResponse(BaseModel):
    """Résultat de la génération."""
    intent: str
    domain: str
    complexity: str
    role: str
    context: str
    task: str
    output_format: str
    constraints: str
    full_prompt: str = Field(..., max_length=8000)

class OptimizeRequest(BaseModel):
    """
    Données pour optimiser un prompt existant.
    Fonctionnalité PRO uniquement.
    """
    prompt_to_optimize: str  # le prompt existant soumis par l'utilisateur

class OptimizeResponse(BaseModel):
    """
    Résultat de l'optimisation.
    Contient le prompt amélioré + scores + analyse.
    """
    score_before:      int          # score qualité avant (0-100)
    score_after:       int          # score qualité après (0-100)
    weaknesses:        List[str]    # faiblesses détectées
    improvements:      List[str]    # améliorations apportées
    optimized_prompt:  str          # prompt amélioré prêt à l'emploi

#  Routes publiques 

@app.get("/")
@limiter.limit("30/minute")
def root(request: Request):
    return {"status": "ok", "message": "PromptCraft API v3.0 🚀", "version": "3.0.0"}

@app.get("/health")
@limiter.limit("30/minute")
def health(request: Request):
    return {"status": "healthy", "graph_ready": graph is not None, "database": "postgresql"}

#  Route : Génération de prompt (Free + Pro) 

@app.post("/generate-prompt", response_model=PromptResponse)
@limiter.limit("10/minute")
async def generate_prompt(
    request: Request,
    body: PromptRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Génère un prompt structuré en 3 étapes via LangGraph.
    Disponible pour tous les utilisateurs (Free + Pro).
    🔒 JWT requis · ⏱️ 10 req/min par IP
    """
    # Nettoyage basique anti-XSS
    import html
    body.user_input = html.escape(body.user_input.strip())
    if not body.user_input:
        raise HTTPException(status_code=422, detail="Le champ user_input ne peut pas être vide.")
    if graph is None:
        raise HTTPException(status_code=503, detail="Agent non initialisé.")

    initial_state = {
        "user_input": body.user_input.strip(),
        "intent": "", "domain": "", "complexity": "",
        "role": "", "context": "", "task": "",
        "output_format": "", "constraints": "",
        "full_prompt": "", "error": "",
        "mode": body.mode or "complet",   # concis | complet | expert
        "lang": body.lang or "fr",
        "target": body.target or "",
        "profile": getattr(current_user, "profile", "") or "",        # fr | en | ar
        # Champs optimisation (vides pour ce pipeline)
        "prompt_to_optimize": None,
        "score_before": None, "score_after": None,
        "weaknesses": None, "improvements": None,
        "optimized_prompt": None,
    }

    try:
        final_state = graph.invoke(initial_state)
    except Exception as e:
        logging.getLogger("promptcraft").exception("Erreur agent")
        raise HTTPException(status_code=500, detail="Erreur interne, veuillez réessayer.")

    if final_state.get("error"):
        raise HTTPException(status_code=500, detail=final_state["error"])

    # Sauvegarde dans PostgreSQL
    prompt_record = PromptHistory(
        user_id=current_user.id,
        user_input=body.user_input.strip(),
        intent=final_state.get("intent", ""),
        domain=final_state.get("domain", ""),
        complexity=final_state.get("complexity", ""),
        role=final_state.get("role", ""),
        context=final_state.get("context", ""),
        task=final_state.get("task", ""),
        output_format=final_state.get("output_format", ""),
        constraints=final_state.get("constraints", ""),
        full_prompt=final_state.get("full_prompt", ""),
    )
    db.add(prompt_record)
    db.commit()
    db.refresh(prompt_record)
    print(f"💾 Prompt #{prompt_record.id} sauvegardé pour {current_user.email}")

    return PromptResponse(
        intent=final_state.get("intent", ""),
        domain=final_state.get("domain", ""),
        complexity=final_state.get("complexity", ""),
        role=final_state.get("role", ""),
        context=final_state.get("context", ""),
        task=final_state.get("task", ""),
        output_format=final_state.get("output_format", ""),
        constraints=final_state.get("constraints", ""),
        full_prompt=final_state.get("full_prompt", ""),
    )

#  Route : Optimisation de prompt (PRO uniquement)

@app.post("/optimize-prompt", response_model=OptimizeResponse)
@limiter.limit("5/minute")
async def optimize_prompt_route(
    request: Request,
    body: OptimizeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Analyse un prompt existant et génère une version améliorée.

    🔒 FONCTIONNALITÉ PRO UNIQUEMENT
    ⏱️ Rate limit : 5 optimisations/minute par IP

    Retourne :
    - Score avant/après (0-100)
    - Faiblesses détectées
    - Améliorations apportées
    - Prompt optimisé prêt à l'emploi

    Note : La vérification du plan Pro sera activée après
    l'intégration de Lemon Squeezy (prochaine étape).
    Pour l'instant, route accessible à tous les users connectés.
    """
    if not body.prompt_to_optimize.strip():
        raise HTTPException(
            status_code=422,
            detail="Le champ prompt_to_optimize ne peut pas être vide."
        )

    if len(body.prompt_to_optimize) < 10:
        raise HTTPException(
            status_code=422,
            detail="Le prompt est trop court pour être analysé (minimum 10 caractères)."
        )

    # Construit l'état initial pour le node optimize_prompt
    initial_state = {
        "user_input": "",
        "intent": "", "domain": "", "complexity": "",
        "role": "", "context": "", "task": "",
        "output_format": "", "constraints": "",
        "full_prompt": "", "error": "",
        # Champ clé : le prompt à optimiser
        "prompt_to_optimize": body.prompt_to_optimize.strip(),
        "score_before": None, "score_after": None,
        "weaknesses": None, "improvements": None,
        "optimized_prompt": None,
    }

    # Appel direct au node optimize_prompt (pas via le graph génération)
    try:
        result_state = optimize_prompt(initial_state)
    except Exception as e:
        logging.getLogger("promptcraft").exception("Erreur optimisation")
        raise HTTPException(status_code=500, detail="Erreur interne, veuillez réessayer.")

    if result_state.get("error"):
        raise HTTPException(status_code=500, detail=result_state["error"])

    print(f"🔧 Prompt optimisé pour {current_user.email} — score {result_state.get('score_before')} → {result_state.get('score_after')}")

    return OptimizeResponse(
        score_before=result_state.get("score_before", 50),
        score_after=result_state.get("score_after", 85),
        weaknesses=result_state.get("weaknesses", []),
        improvements=result_state.get("improvements", []),
        optimized_prompt=result_state.get("optimized_prompt", ""),
    )

# Route : Historique des prompts 

@app.get("/my-prompts")
@limiter.limit("20/minute")
async def my_prompts(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Retourne les 20 derniers prompts générés par l'utilisateur connecté.
    🔒 JWT requis.
    """
    prompts = (
        db.query(PromptHistory)
        .filter(PromptHistory.user_id == current_user.id)
        .order_by(PromptHistory.created_at.desc())
        .limit(20)
        .all()
    )
    return {
        "total": len(prompts),
        "prompts": [
            {
                "id": p.id,
                "user_input": p.user_input,
                "domain": p.domain,
                "complexity": p.complexity,
                "full_prompt": p.full_prompt,
                "is_favorite": getattr(p, "is_favorite", False) or False,
                "tags": getattr(p, "tags", "") or "",
                "collection": getattr(p, "collection", "général") or "général",
                "created_at": p.created_at.isoformat(),
            }
            for p in prompts
        ]
    }


import httpx

class GeminiRequest(BaseModel):
    prompt: str = Field(..., max_length=8000)

@app.post("/ask-gemini")
@limiter.limit("10/minute")
async def ask_gemini(
    request: Request,
    body: GeminiRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Appelle l'API Gemini avec le prompt généré.
    La clé API reste côté serveur — jamais exposée au frontend.
    """
    gemini_key = os.getenv("GEMINI_API_KEY")
    if not gemini_key:
        raise HTTPException(status_code=503, detail="Gemini non configuré.")

    if not body.prompt.strip():
        raise HTTPException(status_code=422, detail="Prompt vide.")

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            res = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={gemini_key}",
                json={"contents": [{"parts": [{"text": body.prompt}]}]}
            )
            data = res.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return {"response": text}
    except Exception as e:
        logging.getLogger("promptcraft").exception("Erreur Gemini")
        raise HTTPException(status_code=500, detail="Erreur interne, veuillez réessayer.")


# 
# MÉMOIRE INTELLIGENTE — favoris, tags, collections
# 

class UpdatePromptMeta(BaseModel):
    is_favorite: Optional[bool] = None
    tags:        Optional[str]  = None
    collection:  Optional[str]  = None

@app.patch("/my-prompts/{prompt_id}")
@limiter.limit("30/minute")
async def update_prompt_meta(
    request: Request,
    prompt_id: int,
    body: UpdatePromptMeta,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prompt = db.query(PromptHistory).filter(
        PromptHistory.id == prompt_id,
        PromptHistory.user_id == current_user.id
    ).first()
    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt non trouvé.")
    if body.is_favorite is not None:
        prompt.is_favorite = body.is_favorite
    if body.tags is not None:
        prompt.tags = body.tags
    if body.collection is not None:
        prompt.collection = body.collection
    db.commit()
    db.refresh(prompt)
    return {"id": prompt.id, "is_favorite": prompt.is_favorite, "tags": prompt.tags, "collection": prompt.collection}

@app.get("/my-prompts/favorites")
@limiter.limit("20/minute")
async def get_favorites(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prompts = (
        db.query(PromptHistory)
        .filter(PromptHistory.user_id == current_user.id, PromptHistory.is_favorite == True)
        .order_by(PromptHistory.created_at.desc())
        .all()
    )
    return {"total": len(prompts), "prompts": [
        {"id": p.id, "user_input": p.user_input, "domain": p.domain,
         "complexity": p.complexity, "full_prompt": p.full_prompt,
         "is_favorite": p.is_favorite,
         "tags": getattr(p, "tags", "") or "",
         "collection": getattr(p, "collection", "général") or "général",
         "created_at": p.created_at.isoformat()}
        for p in prompts
    ]}

@app.get("/my-collections")
@limiter.limit("20/minute")
async def get_collections(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prompts = db.query(PromptHistory).filter(PromptHistory.user_id == current_user.id).all()
    collections = {}
    for p in prompts:
        col = getattr(p, "collection", "général") or "général"
        collections[col] = collections.get(col, 0) + 1
    return {"collections": collections}


# ══════════════════════════════════════════════════════
# PROMPT COACH — explique pourquoi le prompt est meilleur
# ══════════════════════════════════════════════════════
from agent.coach import explain_prompt

class ExplainRequest(BaseModel):
    user_input: str = Field(..., max_length=2000)
    full_prompt: str = Field(..., max_length=8000)
    lang: Optional[str] = "fr"

@app.post("/explain-prompt")
@limiter.limit("10/minute")
def explain_prompt_route(
    request: Request,
    body: ExplainRequest,
    current_user: User = Depends(get_current_user),
):
    if not body.user_input.strip() or not body.full_prompt.strip():
        raise HTTPException(status_code=422, detail="Idée ou prompt manquant.")
    if len(body.user_input) > 2000 or len(body.full_prompt) > 8000:
        raise HTTPException(status_code=422, detail="Texte trop long.")
    try:
        return explain_prompt(body.user_input, body.full_prompt, body.lang or "fr")
    except Exception:
        raise HTTPException(status_code=502, detail="Analyse impossible, réessayez.")


# ══════════════════════════════════════════════════════
# PROFIL — personnalisation automatique des prompts
# ══════════════════════════════════════════════════════
import json as _json

PROFILE_TONES = {"", "formel", "amical", "direct", "pedagogique"}


class ProfileIn(BaseModel):
    job:      str  = Field("", max_length=80)
    tone:     str  = Field("", max_length=20)
    projects: str  = Field("", max_length=300)
    enabled:  bool = True


def _clean_text(value: str) -> str:
    return " ".join((value or "").split())


def _profile_of(user) -> dict:
    try:
        data = _json.loads(getattr(user, "profile", "") or "{}")
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


@app.get("/my-profile")
@limiter.limit("30/minute")
async def get_profile(request: Request, current_user: User = Depends(get_current_user)):
    return {"profile": _profile_of(current_user)}


@app.put("/my-profile")
@limiter.limit("10/minute")
async def save_profile(
    request: Request,
    body: ProfileIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if body.tone not in PROFILE_TONES:
        raise HTTPException(status_code=422, detail="Ton invalide.")
    user = db.query(User).filter(User.id == current_user.id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    data = {
        "job": _clean_text(body.job),
        "tone": body.tone,
        "projects": _clean_text(body.projects),
        "enabled": body.enabled,
    }
    user.profile = _json.dumps(data, ensure_ascii=False)
    db.commit()
    return {"profile": data}


@app.delete("/my-profile")
@limiter.limit("10/minute")
async def delete_profile(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == current_user.id).first()
    if user:
        user.profile = ""
        db.commit()
    return {"message": "Profil supprimé."}

# Route : Infos plan utilisateur 

@app.get("/my-plan")
@limiter.limit("30/minute")
async def my_plan(
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """
    Retourne le plan actuel de l'utilisateur.
    Sera enrichi après intégration Lemon Squeezy.
    """
    return {
        "email": current_user.email,
        "plan": getattr(current_user, 'plan', 'free'),
        "features": {
            "generate_prompt": True,       # Free + Pro
            "optimize_prompt": True,       # Pro uniquement 
            "export": False,               # Pro uniquement 
            "templates": False,            # Pro uniquement 
            "batch": False,                # Expert uniquement
        }
    }