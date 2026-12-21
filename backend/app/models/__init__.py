"""Import every model here so Alembic and `Base.metadata` see all tables."""

from app.models.admin import AdminUser, AuditLog
from app.models.ai import AIModel, AIProvider
from app.models.announcement import Announcement, AnnouncementDelivery
from app.models.conversation import Conversation, Message
from app.models.media import Document, DocumentChunk, ImageGeneration
from app.models.system import SystemSetting
from app.models.usage import UsageLog
from app.models.user import User, UserSettings

__all__ = [
    "AIModel",
    "AIProvider",
    "AdminUser",
    "Announcement",
    "AnnouncementDelivery",
    "AuditLog",
    "Conversation",
    "Document",
    "DocumentChunk",
    "ImageGeneration",
    "Message",
    "SystemSetting",
    "UsageLog",
    "User",
    "UserSettings",
]
