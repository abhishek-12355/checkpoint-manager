"""Custom exceptions for the checkpoint manager library."""


class CheckpointError(Exception):
    """Base exception for checkpoint manager errors."""
    pass


class DependencyError(CheckpointError):
    """Raised when required dependencies are missing."""
    pass

