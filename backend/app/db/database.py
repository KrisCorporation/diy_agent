"""Database models using SQLAlchemy."""

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import DateTime, ForeignKey, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from app.core.config import get_settings

settings = get_settings()

# Ensure data directory exists
Path(settings.database_url.replace("sqlite:///", "")).parent.mkdir(
    parents=True, exist_ok=True
)

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},
    echo=False,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    """Base class for all models."""

    pass


def utcnow() -> datetime:
    """Get current UTC time."""
    return datetime.now(timezone.utc)


class Workspace(Base):
    """A named workspace: a folder that groups conversations."""

    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow
    )

    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="workspace_rel"
    )


class Agent(Base):
    """Agent configuration."""

    __tablename__ = "agents"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    system_prompt: Mapped[str] = mapped_column(Text, default="")
    provider: Mapped[str] = mapped_column(Text, default="ollama")
    model: Mapped[str] = mapped_column(Text, default="")
    # None = the model's own (Modelfile)
    temperature: Mapped[float | None] = mapped_column(nullable=True)
    # JSON: "null" = every tool, "[]" = no tool, '["a","b"]' = those tools
    tools: Mapped[str] = mapped_column(Text, default="null")
    workspace: Mapped[str] = mapped_column(Text, default="")  # Default workspace path
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow
    )

    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="agent", cascade="all, delete-orphan"
    )


class Conversation(Base):
    """Conversation session."""

    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), nullable=False)
    workspace_id: Mapped[int | None] = mapped_column(
        ForeignKey("workspaces.id"), nullable=True
    )
    title: Mapped[str] = mapped_column(Text, default="New conversation")
    workspace: Mapped[str] = mapped_column(Text, default="")  # Path override; "" = inherit

    workspace_rel: Mapped[Workspace | None] = relationship(
        back_populates="conversations"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow
    )

    agent: Mapped[Agent] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )


class Message(Base):
    """Individual message in a conversation."""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id"), nullable=False
    )
    role: Mapped[str] = mapped_column(Text, nullable=False)  # user, assistant, tool
    content: Mapped[str] = mapped_column(Text, default="")
    reasoning: Mapped[str] = mapped_column(Text, default="")  # chain-of-thought
    tool_calls: Mapped[str] = mapped_column(Text, default="[]")  # JSON
    parts: Mapped[str] = mapped_column(Text, default="[]")  # Ordered parts JSON
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


def init_db() -> None:
    """Initialize database tables, then run pending migrations."""
    Base.metadata.create_all(bind=engine)
    _migrate()


# Migration versions, tracked via PRAGMA user_version
_SCHEMA_VERSION = 2


def _migrate() -> None:
    """One-time, versioned data migrations (PRAGMA user_version as marker)."""
    with engine.connect() as conn:
        version = conn.exec_driver_sql("PRAGMA user_version").scalar() or 0

        if version < 1:
            # v1: agents.tools semantics change — "[]" used to mean "every tool"
            # (via `or None`). It now means "no tool", so existing "[]" must become
            # "null" (= every tool) or current agents would lose all their tools.
            from sqlalchemy import text

            conn.execute(
                text("UPDATE agents SET tools = 'null' WHERE tools = '[]' OR tools IS NULL OR tools = ''")
            )
            conn.exec_driver_sql("PRAGMA user_version = 1")
            conn.commit()

    if version < _SCHEMA_VERSION:
        _allow_null_temperature()


def _allow_null_temperature() -> None:
    """v2: agents.temperature becomes nullable. Existing values are kept.

    SQLite cannot drop NOT NULL in place: the column is copied into a new one,
    in one transaction.
    """
    raw = engine.raw_connection()
    try:
        sqlite = raw.driver_connection
        columns = sqlite.execute("PRAGMA table_info(agents)").fetchall()
        not_null = any(c[1] == "temperature" and c[3] for c in columns)
        script = ["BEGIN"]
        if not_null:
            script += [
                "ALTER TABLE agents ADD COLUMN temperature_new FLOAT",
                "UPDATE agents SET temperature_new = temperature",
                "ALTER TABLE agents DROP COLUMN temperature",
                "ALTER TABLE agents RENAME COLUMN temperature_new TO temperature",
            ]
        script += [f"PRAGMA user_version = {_SCHEMA_VERSION}", "COMMIT"]
        try:
            sqlite.executescript(";".join(script))
        except Exception:
            sqlite.rollback()
            raise
    finally:
        raw.close()


def get_db():
    """Dependency for getting database sessions."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
