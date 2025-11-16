"""Checkpoint Manager Library - A library for checkpointing data with metadata management."""

from checkpoint_manager.manager import CheckpointManager
from checkpoint_manager.config import CheckpointManagerConfig
from checkpoint_manager.exceptions import CheckpointError, DependencyError

__version__ = "0.1.0"
__all__ = ["CheckpointManager", "CheckpointManagerConfig", "CheckpointError", "DependencyError"]

