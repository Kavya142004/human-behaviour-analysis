from sqlalchemy.orm import Session

from app.db.models import Notification, User


def notify(db: Session, user: User | None, title: str, body: str, link: str | None = None, urgent: bool = False) -> None:
    """Create an in-app notification, unless the user has turned them off. Alarms always arrive."""
    if user is None or not user.is_active or not (user.notifications_enabled or urgent):
        return
    db.add(Notification(user_id=user.id, title=title[:200], body=body[:500], link=link))
