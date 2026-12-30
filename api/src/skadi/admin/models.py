"""Table of what app admins did."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from skadi.models import Base, Key


class AdminAction(Base):
    """One change by an app admin. It names accounts, never an address or a key."""

    __tablename__ = "admin_actions"

    id: Mapped[Key]
    # Empty after the account is gone, or for a command on the server.
    admin_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str]
    at: Mapped[datetime] = mapped_column(index=True)
