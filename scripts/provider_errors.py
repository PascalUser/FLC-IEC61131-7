#!/usr/bin/env python3
"""Classify provider failures without confusing them with agent-contract errors."""
from __future__ import annotations

import re


class AgentTurnError(ValueError):
    """A failed OpenCode turn, distinct from an invalid result contract."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__("repair request failed: " + reason)


def classify_provider_failure(stderr: str) -> str | None:
    """Return a bounded manifest reason; never store provider text or API keys."""
    msg = (stderr or "").lower()
    if re.search(r"free-models-per-day|free usage limit reached|daily quota|requests[ -]per[ -]day|tokens[ -]per[ -]day", msg):
        return "provider-rate-limit:daily-quota"
    if re.search(r"generate_content_free_tier_requests|requests per minute|free_tier_requests", msg):
        return "provider-rate-limit:requests-per-minute"
    if re.search(r"insufficient.credits|requires more credits|can only afford", msg):
        return "provider-insufficient-credits"
    if re.search(r"quota exceeded|rate limit exceeded|\b429\b", msg):
        return "provider-rate-limit:unknown-window"
    if re.search(r"http\s+402\b|payment required", msg):
        return "provider-insufficient-credits"
    if re.search(r"http\s+401\b|unauthenticated|unauthorized|invalid api[ -]?key|missing api[ -]?key", msg):
        return "provider-authentication"
    if re.search(r"http\s+403\b|permission.denied|access.denied|forbidden", msg):
        return "provider-access-denied"
    if re.search(r"\bmodel\b[^\n]{0,100}\b(?:has been|was|is)\s+(?:deprecated|retired|discontinued)\b", msg):
        return "provider-model-deprecated"
    if re.search(r"model.{0,100}(?:not found|not available|unavailable|unsupported|does not exist)|unsupported model", msg):
        return "provider-model-unavailable"
    if re.search(r"http\s+404\b", msg):
        return "provider-resource-not-found"
    if re.search(r"overloaded|http\s+529\b", msg):
        return "provider-overloaded"
    if re.search(r"http\s+50[0234]\b|service unavailable|bad gateway", msg):
        return "provider-unavailable"
    return None
