import json
import logging
from datetime import datetime
from pathlib import Path
from typing import List

import httpx
from jinja2 import Template

from config import settings

logger = logging.getLogger(__name__)

TEMPLATE_PATH = Path(__file__).parent.parent / "templates" / "teams_card.json"


async def send_teams_notification(
    action: str,
    booking_title: str,
    room_name: str,
    start_time: datetime,
    end_time: datetime,
    organizer: str,
    attendee_emails: List[str] = [],
) -> None:
    """
    Load the Adaptive Card Jinja2 template, render it with the provided
    context, then POST the result to the configured Teams webhook URL.

    This function is intentionally non-blocking and should be invoked via
    FastAPI's BackgroundTasks so it does not delay the HTTP response.

    If TEAMS_WEBHOOK_URL is not configured, a warning is logged and the
    function returns immediately.
    """
    if not settings.TEAMS_WEBHOOK_URL:
        logger.warning(
            "TEAMS_WEBHOOK_URL is not configured - skipping Teams notification "
            "(action=%s, booking=%s)",
            action,
            booking_title,
        )
        return

    # Load template
    try:
        raw_template = TEMPLATE_PATH.read_text(encoding="utf-8")
    except FileNotFoundError:
        logger.error("Teams card template not found at %s", TEMPLATE_PATH)
        return

    # Render template with Jinja2
    template = Template(raw_template)
    rendered = template.render(
        action=action,
        booking_title=booking_title,
        room_name=room_name,
        start_time=start_time.strftime("%d/%m/%Y %H:%M"),
        end_time=end_time.strftime("%d/%m/%Y %H:%M"),
        organizer=organizer,
        attendee_emails=attendee_emails,
        attendees_str=", ".join(attendee_emails) if attendee_emails else "Không có",
    )

    try:
        payload = json.loads(rendered)
    except json.JSONDecodeError as exc:
        logger.error("Failed to parse rendered Teams card JSON: %s", exc)
        return

    # Send to Teams webhook
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                settings.TEAMS_WEBHOOK_URL,
                json=payload,
                headers={"Content-Type": "application/json"},
            )
            response.raise_for_status()
            logger.info(
                "Teams notification sent successfully (action=%s, status=%s)",
                action,
                response.status_code,
            )
    except httpx.HTTPStatusError as exc:
        logger.error(
            "Teams webhook returned error %s: %s",
            exc.response.status_code,
            exc.response.text,
        )
    except httpx.RequestError as exc:
        logger.error("Failed to reach Teams webhook: %s", exc)
