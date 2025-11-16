"""Configuration class for CheckpointManager."""

import logging
from pathlib import Path
from typing import Any, Dict, Optional


class CheckpointManagerConfig:
    """Configuration for CheckpointManager.
    
    Supports loading from YAML files or dictionaries, including nested sections
    in larger configuration files.
    """
    
    def __init__(
        self,
        checkpoint_dir: str = "./.checkpoints",
        compression_enabled: bool = False,
        compression_format: str = "gzip",
        log_level: str = "INFO"
    ):
        """
        Initialize CheckpointManagerConfig.
        
        Args:
            checkpoint_dir: Directory to store checkpoints (default: './.checkpoints')
            compression_enabled: Whether compression is enabled (default: False)
            compression_format: Compression format - 'gzip' or 'bz2' (default: 'gzip')
            log_level: Logging level - 'DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL' (default: 'INFO')
        
        Raises:
            ValueError: If compression_format is not 'gzip' or 'bz2'
        """
        if compression_format not in ("gzip", "bz2"):
            raise ValueError(f"compression_format must be 'gzip' or 'bz2', got '{compression_format}'")
        
        self.checkpoint_dir = checkpoint_dir
        self.compression_enabled = compression_enabled
        self.compression_format = compression_format
        self.log_level = log_level
    
    @classmethod
    def from_yaml_file(
        cls,
        path: str,
        section: Optional[str] = None
    ) -> "CheckpointManagerConfig":
        """
        Load configuration from a YAML file.
        
        Args:
            path: Path to the YAML file
            section: Optional section name to extract from the YAML file.
                    If provided, looks for config under this key (e.g., 'checkpoint_manager')
        
        Returns:
            CheckpointManagerConfig instance
        
        Raises:
            ImportError: If PyYAML is not installed
            FileNotFoundError: If the YAML file doesn't exist
            ValueError: If the configuration is invalid
        """
        logger = logging.getLogger(__name__)
        logger.debug(f"Loading configuration from YAML file: {path}")
        
        try:
            import yaml
        except ImportError:
            logger.error("PyYAML is not installed")
            raise ImportError(
                "PyYAML is required to load YAML configuration. "
                "Install it with: pip install pyyaml"
            )
        
        yaml_path = Path(path)
        if not yaml_path.exists():
            logger.error(f"Configuration file not found: {path}")
            raise FileNotFoundError(f"Configuration file not found: {path}")
        
        try:
            with open(yaml_path, 'r') as f:
                data = yaml.safe_load(f)
            logger.debug(f"Successfully parsed YAML file: {path}")
        except Exception as e:
            logger.error(f"Failed to parse YAML file {path}: {e}")
            raise ValueError(f"Failed to parse YAML file: {e}")
        
        if section:
            if not isinstance(data, dict) or section not in data:
                logger.error(f"Section '{section}' not found in YAML file")
                raise ValueError(
                    f"Section '{section}' not found in YAML file. "
                    f"Available top-level keys: {list(data.keys()) if isinstance(data, dict) else 'N/A'}"
                )
            data = data[section]
            logger.debug(f"Extracted section '{section}' from YAML file")
        
        config = cls.from_dict(data)
        logger.info(f"Configuration loaded successfully from {path}")
        return config
    
    @classmethod
    def from_yaml_dict(
        cls,
        data: Dict[str, Any],
        section: Optional[str] = None
    ) -> "CheckpointManagerConfig":
        """
        Load configuration from a YAML dictionary (already parsed).
        
        Args:
            data: Dictionary containing YAML data
            section: Optional section name to extract from the dictionary.
                    If provided, looks for config under this key
        
        Returns:
            CheckpointManagerConfig instance
        
        Raises:
            ValueError: If the configuration is invalid
        """
        if section:
            if not isinstance(data, dict) or section not in data:
                raise ValueError(
                    f"Section '{section}' not found in dictionary. "
                    f"Available keys: {list(data.keys()) if isinstance(data, dict) else 'N/A'}"
                )
            data = data[section]
        
        return cls.from_dict(data)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CheckpointManagerConfig":
        """
        Load configuration from a dictionary.
        
        Args:
            data: Dictionary containing configuration. Expected keys:
                - checkpoint_dir: str (optional)
                - compression: dict with 'enabled' (bool) and 'format' (str) keys (optional)
                - log_level: str (optional) - 'DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'
        
        Returns:
            CheckpointManagerConfig instance
        
        Raises:
            ValueError: If the configuration is invalid
        """
        logger = logging.getLogger(__name__)
        
        if not isinstance(data, dict):
            logger.error(f"Configuration data must be a dictionary, got {type(data)}")
            raise ValueError(f"Configuration data must be a dictionary, got {type(data)}")
        
        checkpoint_dir = data.get("checkpoint_dir", "./.checkpoints")
        log_level = data.get("log_level", "INFO")
        
        compression_data = data.get("compression", {})
        if isinstance(compression_data, dict):
            compression_enabled = compression_data.get("enabled", False)
            compression_format = compression_data.get("format", "gzip")
        else:
            # Backward compatibility: if compression is a boolean
            compression_enabled = bool(compression_data) if compression_data else False
            compression_format = "gzip"
        
        logger.debug(f"Creating config: checkpoint_dir={checkpoint_dir}, compression_enabled={compression_enabled}, compression_format={compression_format}, log_level={log_level}")
        
        return cls(
            checkpoint_dir=checkpoint_dir,
            compression_enabled=compression_enabled,
            compression_format=compression_format,
            log_level=log_level
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """
        Convert configuration to a dictionary.
        
        Returns:
            Dictionary representation of the configuration
        """
        return {
            "checkpoint_dir": self.checkpoint_dir,
            "compression": {
                "enabled": self.compression_enabled,
                "format": self.compression_format
            },
            "log_level": self.log_level
        }

