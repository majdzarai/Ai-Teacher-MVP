"""
Avatar Module - AI Teacher Avatar with D-ID integration.

Exports avatar controller and D-ID streaming client.
"""

from avatar.did_client import DIDStreamClient, DIDStreamError, VideoFrame, AudioChunk
from avatar.avatar_controller import AvatarController

__all__ = [
    "AvatarController",
    "DIDStreamClient",
    "DIDStreamError",
    "VideoFrame",
    "AudioChunk",
]
