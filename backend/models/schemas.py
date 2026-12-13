# =============================================================================
# Fichier : backend/models/schemas.py
# Rôle    : Tables PostgreSQL — User + PromptHistory
# Auteur  : DIAWANE Ramatoulaye
# =============================================================================

from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from db.database import Base

# Alors là , je vous présente la classe User, qui est une table dans notre base de données PostgreSQL. Elle est super importante car elle stocke les comptes utilisateurs. On a deux types de comptes : ceux qui s'inscrivent avec un email et un mot de passe (auth_provider = "local") et ceux qui se connectent via Google OAuth (auth_provider = "google").
class User(Base):
    """
    Table 'users' — stocke les comptes utilisateurs.
    Supporte deux types de comptes :
    - auth_provider = "local"  → inscription email/mot de passe
    - auth_provider = "google" → connexion Google OAuth
    """
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    email = Column(String(255), unique=True, nullable=False, index=True)

    hashed_password = Column(
        String(255),
        nullable=True,   # nullable pour les users Google (pas de mot de passe)
        default="",
    )
    # ici on a des colonnes pour stocker le nom, le profil et la photo de profil de l'utilisateur. La colonne 'picture' est utilisée pour les comptes Google, tandis que pour les comptes locaux, elle reste vide.
    name = Column(String(100), nullable=True, default="")
    profile = Column(Text, default="")

    picture = Column(
        String(500),
        nullable=True,
        default="",
        # Photo de profil Google
        # Vide pour les comptes classiques
    )
    # La colonne 'auth_provider' est super importante car elle nous dit comment l'utilisateur s'est inscrit. Si c'est un compte local, on met "local", et si c'est via Google, on met "google". Cela nous permet de gérer les utilisateurs différemment selon leur méthode d'inscription.
    auth_provider = Column(
        String(20),
        nullable=False,
        default="local",
        # "local"  = compte créé avec email/mot de passe
        # "google" = compte créé via Google OAuth
    )
    # ici on a une colonne pour stocker la date et l'heure de création du compte. On utilise la fonction datetime.now(timezone.utc) pour obtenir l'heure actuelle en UTC. Cela nous permet de savoir quand chaque utilisateur a été créé.
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relation avec PromptHistory
    prompts = relationship(
        "PromptHistory",
        back_populates="user",
        cascade="all, delete",
    )

    def __repr__(self):
        return f"<User id={self.id} email={self.email} provider={self.auth_provider}>"

# Ici, nous avons la classe PromptHistory, qui est une autre table dans notre base de données PostgreSQL. Elle est utilisée pour sauvegarder chaque prompt généré par les utilisateurs. Chaque prompt est lié à un utilisateur via la colonne user_id, qui est une clé étrangère pointant vers la table users. Cette table contient des informations sur le prompt, comme le mode, l'entrée de l'utilisateur, l'intention, le domaine, la complexité, le rôle, le contexte, la tâche, le format de sortie, les contraintes, le prompt complet, si c'est un favori ou non, les tags associés, la collection à laquelle il appartient, un token de partage et si le prompt est partagé ou non. Elle a également une colonne created_at pour enregistrer la date et l'heure de création du prompt.
class PromptHistory(Base):
    """
    Table 'prompt_history' — sauvegarde chaque prompt généré.
    Liée à la table users via user_id (ForeignKey).
    """
    __tablename__ = "prompt_history"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    # on a une colonne 'mode' qui indique le mode du prompt. Par défaut, il est défini sur "complet", mais vous pouvez le changer selon vos besoins. Cela nous permet de savoir comment le prompt a été généré.
    mode = Column(String(20), nullable=False, default="complet") 
    
    user_input   = Column(Text, nullable=False)
    intent       = Column(Text, nullable=True, default="")
    domain       = Column(String(50), nullable=True, default="autre")
    complexity   = Column(String(20), nullable=True, default="medium")
    role         = Column(Text, nullable=True, default="")
    context      = Column(Text, nullable=True, default="")
    task         = Column(Text, nullable=True, default="")
    output_format = Column(Text, nullable=True, default="")
    constraints  = Column(Text, nullable=True, default="")
    full_prompt  = Column(Text, nullable=True, default="")
    is_favorite = Column(Boolean, default=False)
    tags = Column(Text, default="")
    collection = Column(String(100), default="général")
    share_token = Column(String(32), nullable=True)
    is_shared = Column(Boolean, default=False)

    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    # ça c'est la relation entre la table PromptHistory et la table User. Chaque prompt appartient à un utilisateur, et cette relation nous permet de naviguer facilement entre les deux tables. On peut accéder à l'utilisateur d'un prompt via prompt.user, et on peut accéder aux prompts d'un utilisateur via user.prompts.
    user = relationship("User", back_populates="prompts")
    # fonction __repr__ qui retourne une représentation en chaîne de caractères de l'objet PromptHistory. Cela nous permet de voir rapidement les informations importantes d'un prompt, comme son identifiant, l'identifiant de l'utilisateur qui l'a créé et le domaine auquel il appartient.
    def __repr__(self):
        return f"<PromptHistory id={self.id} user_id={self.user_id} domain={self.domain}>"