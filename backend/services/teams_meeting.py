import logging
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


class MeetingLinkProvider(ABC):
    """Abstract base class for Teams meeting link providers."""

    @abstractmethod
    async def create_meeting(
        self,
        title: str,
        start_time: datetime,
        end_time: datetime,
        organizer_email: str,
    ) -> Optional[str]:
        """
        Create an online meeting and return its join URL, or None if unavailable.
        """


class ManualMeetingProvider(MeetingLinkProvider):
    """
    Passive provider - does nothing.
    Users are expected to paste a Teams meeting link themselves when creating a booking.
    """

    async def create_meeting(
        self,
        title: str,
        start_time: datetime,
        end_time: datetime,
        organizer_email: str,
    ) -> Optional[str]:
        return None


class GraphAPIMeetingProvider(MeetingLinkProvider):
    """
    Placeholder for Microsoft Graph API integration.

    To implement fully:
      1. Acquire an OAuth2 token via client credentials flow using
         AZURE_TENANT_ID, AZURE_CLIENT_ID, and AZURE_CLIENT_SECRET.
      2. POST to https://graph.microsoft.com/v1.0/users/{organizer}/onlineMeetings
      3. Return the joinWebUrl from the response.
    """

    async def create_meeting(
        self,
        title: str,
        start_time: datetime,
        end_time: datetime,
        organizer_email: str,
    ) -> Optional[str]:
        logger.warning(
            "Graph API chưa cấu hình - set AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET "
            "để bật tính năng tự động tạo link Teams meeting."
        )
        return None


def get_meeting_provider() -> MeetingLinkProvider:
    """
    Factory that returns the appropriate MeetingLinkProvider based on settings.
    If ENABLE_AUTO_TEAMS_MEETING is True, returns GraphAPIMeetingProvider.
    Otherwise returns ManualMeetingProvider.
    """
    from config import settings  # local import to avoid circular at module load

    if settings.ENABLE_AUTO_TEAMS_MEETING:
        return GraphAPIMeetingProvider()
    return ManualMeetingProvider()
