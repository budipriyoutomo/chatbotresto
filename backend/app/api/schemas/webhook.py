"""WUZAPI webhook payload schema (07 §7).

⚠️ The real WUZAPI event shape is still an open question (07 §9). This model follows the
documented example and stays permissive (``extra="ignore"``) so unknown fields do not 422 a
provider we cannot 4xx back into a retry loop. Verification changes this file and the mapping
in the router only.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class WuzapiWebhookPayload(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    instance_id: str = Field(alias="instance_id")
    message_id: str | None = Field(default=None, alias="message_id")
    from_number: str = Field(default="", alias="from")
    sender_name: str | None = Field(default=None, alias="sender_name")
    message_type: str = Field(default="text", alias="type")
    text: str | None = Field(default=None, alias="text")
