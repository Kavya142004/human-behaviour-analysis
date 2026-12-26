import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Double,
    ForeignKey,
    Index,
    MetaData,
    String,
    TypeDecorator,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.mysql import DATETIME, VARBINARY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

ROLES = ("user", "admin")


class UtcDateTime(TypeDecorator):
    """MySQL does not store a time zone. We save UTC and add the zone again when reading."""

    impl = DATETIME(fsp=6)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(UTC).replace(tzinfo=None) if value else None

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value else None


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    # FLOAT has only 7 digits in MySQL, so numbers are saved as DOUBLE.
    type_annotation_map = {datetime: UtcDateTime, float: Double}


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def created() -> Mapped[datetime]:
    return mapped_column(default=lambda: datetime.now(UTC))


def fk(target: str, *, ondelete: str = "CASCADE", **kwargs) -> Mapped:
    return mapped_column(ForeignKey(target, ondelete=ondelete), **kwargs)


def one_of(column: str, values: tuple[str, ...]) -> CheckConstraint:
    allowed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=column)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        one_of("role", ROLES),
        one_of("theme", ("system", "light", "dark")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default=ROLES[0])
    is_active: Mapped[bool] = mapped_column(default=True)
    theme: Mapped[str] = mapped_column(String(10), default="system")
    notifications_enabled: Mapped[bool] = mapped_column(default=True)
    zone: Mapped[str] = mapped_column(String(50), default="Asia/Kolkata")  # a day starts at midnight there
    created_at: Mapped[datetime] = created()
    last_login_at: Mapped[datetime | None]


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created()

    user: Mapped[User] = relationship()


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_created", "user_id", text("created_at DESC")),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(String(500))
    link: Mapped[str | None] = mapped_column(String(300))
    read_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_created", text("created_at DESC")),)

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL")
    action: Mapped[str] = mapped_column(String(50))
    target: Mapped[str] = mapped_column(String(200))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = created()

    actor: Mapped[User | None] = relationship()


class Recording(Base):
    """One measurement without a gap. The motion itself is not saved, only the last seconds that are still needed."""

    __tablename__ = "recordings"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    started_at: Mapped[datetime]
    is_example: Mapped[bool] = mapped_column(default=False)
    samples: Mapped[int] = mapped_column(default=0)  # received without a gap, the phone continues here
    rest: Mapped[bytes] = mapped_column(VARBINARY(600), default=b"")  # samples for the next window
    chances: Mapped[list[float]] = mapped_column(JSON, default=list)  # last answer of the network
    # How good is the wireless link?
    packets: Mapped[int] = mapped_column(default=0)
    repeated: Mapped[int] = mapped_column(default=0)
    received_bytes: Mapped[int] = mapped_column(default=0)
    delay: Mapped[float] = mapped_column(default=0)  # seconds from the last sample to the server


class Segment(Base):
    """A time in which a person did the same thing."""

    __tablename__ = "segments"
    __table_args__ = (
        one_of("activity", ("still", "walking", "stairs", "running")),
        Index("ix_segments_user_start", "user_id", "started_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = fk("users.id")
    recording_id: Mapped[uuid.UUID | None] = fk("recordings.id", index=True)
    activity: Mapped[str] = mapped_column(String(10))
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime]


class Share(Base):
    """The owner lets another person see the days, for example a daughter or a doctor."""

    __tablename__ = "shares"
    __table_args__ = (UniqueConstraint("owner_id", "viewer_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[uuid.UUID] = fk("users.id")
    viewer_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    created_at: Mapped[datetime] = created()

    owner: Mapped[User] = relationship(foreign_keys=owner_id)
    viewer: Mapped[User] = relationship(foreign_keys=viewer_id)


class Finding(Base):
    """Something unusual in a day. Each kind is reported only once a day."""

    __tablename__ = "findings"
    __table_args__ = (UniqueConstraint("user_id", "day", "kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = fk("users.id")
    day: Mapped[date]
    kind: Mapped[str] = mapped_column(String(10))
    text: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = created()


class Alarm(Base):
    """A fall that nobody stopped on the phone, or a call for help. The phone chooses the number, so it can send an
    alarm again after a bad connection and it still exists only once."""

    __tablename__ = "alarms"
    __table_args__ = (one_of("reason", ("no_answer", "help", "test")),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    reason: Mapped[str] = mapped_column(String(10))
    happened_at: Mapped[datetime]
    created_at: Mapped[datetime] = created()
    taken_at: Mapped[datetime | None]
    taken_by_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL")

    user: Mapped[User] = relationship(foreign_keys=user_id)
    taken_by: Mapped[User | None] = relationship(foreign_keys=taken_by_id)
