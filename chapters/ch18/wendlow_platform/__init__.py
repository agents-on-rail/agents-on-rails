"""Wendlow Home's agent platform: what every team's agent inherits (Chapter 18)."""

from .factory import PlatformError, build_app
from .registry import REGISTRY, AgentRecord

__all__ = ["AgentRecord", "PlatformError", "REGISTRY", "build_app"]
