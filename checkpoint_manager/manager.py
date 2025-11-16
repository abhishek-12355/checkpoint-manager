"""Checkpoint Manager - Main class for managing checkpoints."""

import gzip
import bz2
import json
import logging
import pickle
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple, Union

from checkpoint_manager.exceptions import CheckpointError, DependencyError
from checkpoint_manager.config import CheckpointManagerConfig


class CheckpointManager:
    """Manages checkpoints with metadata storage and retrieval."""
    
    METADATA_FILE = "metadata.json"
    
    def __init__(
        self,
        checkpoint_dir: Optional[str] = None,
        config: Optional[CheckpointManagerConfig] = None,
        config_file: Optional[str] = None,
        compression_enabled: Optional[bool] = None,
        compression_format: Optional[str] = None,
        log_level: Optional[str] = None
    ):
        """
        Initialize the CheckpointManager.
        
        Args:
            checkpoint_dir: Directory to store checkpoints. Overrides config if provided.
            config: CheckpointManagerConfig instance. If provided, other parameters override it.
            config_file: Path to YAML config file. For backward compatibility.
                        If provided, loads config from file (unless config is also provided).
            compression_enabled: Whether compression is enabled. Overrides config if provided.
            compression_format: Compression format ('gzip' or 'bz2'). Overrides config if provided.
            log_level: Logging level ('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL').
                      Overrides config if provided.
        
        Note:
            Parameter precedence (highest to lowest):
            1. Individual parameters (checkpoint_dir, compression_enabled, compression_format, log_level)
            2. config parameter
            3. config_file parameter
            4. Defaults
        """
        # Load config from file if provided and no config object given
        if config is None and config_file is not None:
            config = CheckpointManagerConfig.from_yaml_file(config_file)
        
        # Use config defaults if no config provided
        if config is None:
            config = CheckpointManagerConfig()
        
        # Override config with individual parameters if provided
        final_checkpoint_dir = checkpoint_dir if checkpoint_dir is not None else config.checkpoint_dir
        final_compression_enabled = compression_enabled if compression_enabled is not None else config.compression_enabled
        final_compression_format = compression_format if compression_format is not None else config.compression_format
        final_log_level = log_level if log_level is not None else config.log_level
        
        # Setup logging
        self._setup_logging(final_log_level)
        self.logger = logging.getLogger(__name__)
        
        self.logger.info("Initializing CheckpointManager")
        self.logger.debug(f"Configuration: checkpoint_dir={final_checkpoint_dir}, "
                         f"compression_enabled={final_compression_enabled}, "
                         f"compression_format={final_compression_format}, "
                         f"log_level={final_log_level}")
        
        # Validate compression format
        if final_compression_format not in ("gzip", "bz2"):
            self.logger.error(f"Invalid compression format: {final_compression_format}")
            raise ValueError(f"compression_format must be 'gzip' or 'bz2', got '{final_compression_format}'")
        
        self.checkpoint_dir = Path(final_checkpoint_dir).resolve()
        self.metadata_path = self.checkpoint_dir / self.METADATA_FILE
        self.compression_enabled = final_compression_enabled
        self.compression_format = final_compression_format
        
        # Create checkpoint directory if it doesn't exist
        self.logger.debug(f"Creating checkpoint directory: {self.checkpoint_dir}")
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        self.logger.info(f"Checkpoint directory: {self.checkpoint_dir}")
        
        # Initialize or load metadata
        self._metadata = self._load_metadata()
        self.logger.debug(f"Loaded {len(self._metadata)} checkpoint(s) from metadata")
        
        # Validate and remove orphaned files on initialization
        self._validate_and_cleanup_orphaned_files()
        
        self.logger.info("CheckpointManager initialized successfully")
    
    def _setup_logging(self, log_level: str):
        """Configure logging for the checkpoint manager."""
        logger = logging.getLogger(__name__)
        
        # Only configure if not already configured (avoid duplicate handlers)
        if logger.handlers:
            # Update level if logger already exists
            logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
            return
        
        # Set log level
        numeric_level = getattr(logging, log_level.upper(), logging.INFO)
        logger.setLevel(numeric_level)
        
        # Create console handler if none exists
        if not logger.handlers:
            handler = logging.StreamHandler()
            handler.setLevel(numeric_level)
            
            # Create formatter
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
            handler.setFormatter(formatter)
            
            logger.addHandler(handler)
        
        # Prevent propagation to root logger to avoid duplicate messages
        logger.propagate = False
    
    def _load_metadata(self) -> Dict[str, Dict[str, Any]]:
        """Load metadata from JSON file, creating empty dict if file doesn't exist."""
        if self.metadata_path.exists():
            self.logger.debug(f"Loading metadata from {self.metadata_path}")
            try:
                with open(self.metadata_path, 'r') as f:
                    metadata = json.load(f)
                self.logger.debug(f"Successfully loaded metadata with {len(metadata)} checkpoint(s)")
                return metadata
            except (json.JSONDecodeError, IOError) as e:
                self.logger.error(f"Failed to load metadata file {self.metadata_path}: {e}")
                raise CheckpointError(f"Failed to load metadata file: {e}")
        self.logger.debug("No existing metadata file found, starting with empty metadata")
        return {}
    
    def _save_metadata(self):
        """Save metadata to JSON file."""
        self.logger.debug(f"Saving metadata to {self.metadata_path}")
        try:
            with open(self.metadata_path, 'w') as f:
                json.dump(self._metadata, f, indent=2)
            self.logger.debug(f"Successfully saved metadata with {len(self._metadata)} checkpoint(s)")
        except IOError as e:
            self.logger.error(f"Failed to save metadata file {self.metadata_path}: {e}")
            raise CheckpointError(f"Failed to save metadata file: {e}")
    
    def _validate_and_cleanup_orphaned_files(self):
        """Validate metadata and remove orphaned files (files without metadata entries)."""
        if not self.checkpoint_dir.exists():
            self.logger.debug("Checkpoint directory does not exist, skipping orphan cleanup")
            return
        
        self.logger.debug("Validating and cleaning up orphaned files")
        
        # Get all files in checkpoint directory (excluding metadata.json)
        all_files = set(
            f.name for f in self.checkpoint_dir.iterdir() 
            if f.is_file() and f.name != self.METADATA_FILE
        )
        
        # Get all files referenced in metadata
        referenced_files = set()
        for checkpoint_data in self._metadata.values():
            file_path = checkpoint_data.get('file_path')
            if file_path:
                # Extract just the filename from the path
                referenced_files.add(Path(file_path).name)
        
        # Find orphaned files
        orphaned_files = all_files - referenced_files
        
        if orphaned_files:
            self.logger.info(f"Found {len(orphaned_files)} orphaned file(s) to clean up")
            # Remove orphaned files
            for orphaned_file in orphaned_files:
                orphaned_path = self.checkpoint_dir / orphaned_file
                try:
                    orphaned_path.unlink()
                    self.logger.debug(f"Removed orphaned file: {orphaned_file}")
                except OSError as e:
                    self.logger.warning(f"Failed to remove orphaned file {orphaned_file}: {e}")
        else:
            self.logger.debug("No orphaned files found")
    
    def _generate_timestamp(self) -> str:
        """Generate a filesystem-safe timestamp string."""
        return datetime.now().strftime("%Y%m%d_%H%M%S")
    
    def _is_pandas_dataframe(self, obj: Any) -> bool:
        """Check if object is a pandas DataFrame."""
        try:
            import pandas as pd
            return isinstance(obj, pd.DataFrame)
        except ImportError:
            return False
    
    def _check_parquet_dependencies(self):
        """Check if parquet dependencies are available."""
        self.logger.debug("Checking for parquet dependencies")
        try:
            import pyarrow
            self.logger.debug("Found pyarrow for parquet support")
        except ImportError:
            try:
                import fastparquet
                self.logger.debug("Found fastparquet for parquet support")
            except ImportError:
                self.logger.error("Neither pyarrow nor fastparquet is installed")
                raise DependencyError(
                    "pandas DataFrame detected but neither 'pyarrow' nor 'fastparquet' "
                    "is installed. Please install one of them: "
                    "pip install pyarrow  or  pip install fastparquet"
                )
    
    def _save_as_parquet(self, df: Any, file_path: Path):
        """Save pandas DataFrame as parquet file with optional compression."""
        self._check_parquet_dependencies()
        self.logger.debug(f"Saving DataFrame as parquet to {file_path}")
        try:
            import pandas as pd
            
            # Map compression format to parquet compression codec
            if self.compression_enabled:
                # Map gzip/bz2 to parquet compression
                # Parquet supports: snappy, gzip, brotli, lz4, zstd
                # We'll use 'gzip' for gzip format, and 'snappy' as fallback for bz2
                # (parquet doesn't support bz2 directly, but we can use snappy which is fast)
                compression_codec = 'gzip' if self.compression_format == 'gzip' else 'snappy'
                self.logger.debug(f"Using parquet compression codec: {compression_codec}")
            else:
                compression_codec = None
            
            df.to_parquet(file_path, engine='auto', compression=compression_codec)
            file_size = file_path.stat().st_size
            self.logger.info(f"Successfully saved DataFrame as parquet ({file_size} bytes)")
        except Exception as e:
            self.logger.error(f"Failed to save DataFrame as parquet to {file_path}: {e}")
            raise CheckpointError(f"Failed to save DataFrame as parquet: {e}")
    
    def _save_as_pickle(self, obj: Any, file_path: Path):
        """Save object as pickle file with optional compression."""
        self.logger.debug(f"Saving object as pickle to {file_path}")
        try:
            if self.compression_enabled:
                self.logger.debug(f"Using {self.compression_format} compression")
                if self.compression_format == 'gzip':
                    with gzip.open(file_path, 'wb') as f:
                        pickle.dump(obj, f)
                else:  # bz2
                    with bz2.open(file_path, 'wb') as f:
                        pickle.dump(obj, f)
            else:
                with open(file_path, 'wb') as f:
                    pickle.dump(obj, f)
            file_size = file_path.stat().st_size
            self.logger.info(f"Successfully saved object as pickle ({file_size} bytes)")
        except Exception as e:
            self.logger.error(f"Failed to save object as pickle to {file_path}: {e}")
            raise CheckpointError(f"Failed to save object as pickle: {e}")
    
    def save(
        self,
        name: str,
        data: Any,
        description: str = "",
        custom_metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Save data as a checkpoint.
        
        Args:
            name: Name of the checkpoint
            data: Data to save (picklable object or pandas DataFrame)
            description: Description of the checkpoint
            custom_metadata: Custom metadata dictionary (e.g., pipeline status)
        
        Returns:
            Path to the saved checkpoint file
        """
        self.logger.info(f"Saving checkpoint '{name}'")
        
        if custom_metadata is None:
            custom_metadata = {}
        
        # Determine data type and file extension
        is_dataframe = self._is_pandas_dataframe(data)
        data_type = "pandas" if is_dataframe else "pickle"
        self.logger.debug(f"Data type detected: {data_type}")
        
        # Set extension based on data type and compression
        if is_dataframe:
            extension = "parquet"  # Parquet compression is internal
        else:
            if self.compression_enabled:
                extension = f"pkl.{self.compression_format}"
            else:
                extension = "pkl"
        
        # Generate timestamped filename
        timestamp = self._generate_timestamp()
        filename = f"{name}_{timestamp}.{extension}"
        file_path = self.checkpoint_dir / filename
        self.logger.debug(f"Generated filename: {filename}")
        
        # Save data
        if is_dataframe:
            self._save_as_parquet(data, file_path)
        else:
            self._save_as_pickle(data, file_path)
        
        # Update metadata
        self._metadata[name] = {
            "description": description,
            "timestamp": datetime.now().isoformat(),
            "custom_metadata": custom_metadata,
            "file_path": str(file_path.relative_to(self.checkpoint_dir)),
            "data_type": data_type,
            "compression_enabled": self.compression_enabled,
            "compression_format": self.compression_format if self.compression_enabled else None
        }
        
        # Save metadata
        self._save_metadata()
        
        self.logger.info(f"Checkpoint '{name}' saved successfully to {file_path}")
        return str(file_path)
    
    def load(self, name: str) -> Tuple[Any, Dict[str, Any]]:
        """
        Load a checkpoint by name.
        
        Args:
            name: Name of the checkpoint to load
        
        Returns:
            Tuple of (data, metadata)
        
        Raises:
            CheckpointError: If checkpoint not found
        """
        self.logger.info(f"Loading checkpoint '{name}'")
        
        if name not in self._metadata:
            self.logger.error(f"Checkpoint '{name}' not found in metadata")
            raise CheckpointError(f"Checkpoint '{name}' not found")
        
        metadata = self._metadata[name]
        file_path = self.checkpoint_dir / metadata['file_path']
        self.logger.debug(f"Loading from file: {file_path}")
        
        if not file_path.exists():
            self.logger.error(f"Checkpoint file not found: {file_path}")
            raise CheckpointError(f"Checkpoint file not found: {file_path}")
        
        # Load data based on type
        data_type = metadata.get('data_type', 'pickle')
        compression_enabled = metadata.get('compression_enabled', False)
        compression_format = metadata.get('compression_format')
        
        self.logger.debug(f"Loading {data_type} data (compression: {compression_enabled}, format: {compression_format})")
        
        if data_type == 'pandas':
            try:
                import pandas as pd
                data = pd.read_parquet(file_path)
                self.logger.info(f"Successfully loaded DataFrame from parquet file")
            except Exception as e:
                self.logger.error(f"Failed to load parquet file {file_path}: {e}")
                raise CheckpointError(f"Failed to load parquet file: {e}")
        else:
            try:
                # Check if file is compressed by extension or metadata
                file_ext = file_path.suffix
                is_compressed = compression_enabled or file_ext in ('.gz', '.bz2')
                
                if is_compressed:
                    # Determine compression format from extension or metadata
                    if file_ext == '.gz' or compression_format == 'gzip':
                        self.logger.debug("Loading with gzip decompression")
                        with gzip.open(file_path, 'rb') as f:
                            data = pickle.load(f)
                    elif file_ext == '.bz2' or compression_format == 'bz2':
                        self.logger.debug("Loading with bz2 decompression")
                        with bz2.open(file_path, 'rb') as f:
                            data = pickle.load(f)
                    else:
                        # Fallback: try to detect from extension
                        if file_path.suffixes[-1] == '.gz':
                            self.logger.debug("Loading with gzip decompression (detected from extension)")
                            with gzip.open(file_path, 'rb') as f:
                                data = pickle.load(f)
                        elif file_path.suffixes[-1] == '.bz2':
                            self.logger.debug("Loading with bz2 decompression (detected from extension)")
                            with bz2.open(file_path, 'rb') as f:
                                data = pickle.load(f)
                        else:
                            # Default to uncompressed
                            self.logger.debug("Loading uncompressed pickle file")
                            with open(file_path, 'rb') as f:
                                data = pickle.load(f)
                else:
                    self.logger.debug("Loading uncompressed pickle file")
                    with open(file_path, 'rb') as f:
                        data = pickle.load(f)
                self.logger.info(f"Successfully loaded pickle data")
            except Exception as e:
                self.logger.error(f"Failed to load pickle file {file_path}: {e}")
                raise CheckpointError(f"Failed to load pickle file: {e}")
        
        self.logger.info(f"Checkpoint '{name}' loaded successfully")
        return data, metadata
    
    def get_metadata(self, name: str) -> Dict[str, Any]:
        """
        Get metadata for a checkpoint without loading the data.
        
        Args:
            name: Name of the checkpoint
        
        Returns:
            Metadata dictionary
        
        Raises:
            CheckpointError: If checkpoint not found
        """
        self.logger.debug(f"Getting metadata for checkpoint '{name}'")
        
        if name not in self._metadata:
            self.logger.error(f"Checkpoint '{name}' not found in metadata")
            raise CheckpointError(f"Checkpoint '{name}' not found")
        
        return self._metadata[name].copy()
    
    def list_checkpoints(self) -> List[str]:
        """
        List all available checkpoint names.
        
        Returns:
            List of checkpoint names
        """
        checkpoints = list(self._metadata.keys())
        self.logger.debug(f"Listing {len(checkpoints)} checkpoint(s)")
        return checkpoints
    
    def cleanup(self, names: Union[str, List[str], None] = None) -> List[str]:
        """
        Delete checkpoint(s).
        
        Args:
            names: Checkpoint name(s) to delete. Can be:
                - str: Single checkpoint name
                - List[str]: List of checkpoint names
                - "all": Delete all checkpoints
                - None: Same as "all"
        
        Returns:
            List of deleted checkpoint names
        
        Raises:
            CheckpointError: If checkpoint not found
        """
        if names is None or names == "all":
            names_to_delete = list(self._metadata.keys())
            self.logger.info(f"Cleaning up all checkpoints ({len(names_to_delete)} checkpoint(s))")
        elif isinstance(names, str):
            names_to_delete = [names]
            self.logger.info(f"Cleaning up checkpoint '{names}'")
        else:
            names_to_delete = names
            self.logger.info(f"Cleaning up {len(names_to_delete)} checkpoint(s)")
        
        deleted = []
        
        for name in names_to_delete:
            if name not in self._metadata:
                self.logger.error(f"Checkpoint '{name}' not found in metadata")
                raise CheckpointError(f"Checkpoint '{name}' not found")
            
            # Get file path from metadata
            file_path = self.checkpoint_dir / self._metadata[name]['file_path']
            self.logger.debug(f"Deleting checkpoint '{name}' from {file_path}")
            
            # Delete data file
            if file_path.exists():
                try:
                    file_path.unlink()
                    self.logger.debug(f"Deleted checkpoint file: {file_path}")
                except OSError as e:
                    self.logger.error(f"Failed to delete checkpoint file {file_path}: {e}")
                    raise CheckpointError(f"Failed to delete checkpoint file: {e}")
            else:
                self.logger.warning(f"Checkpoint file does not exist: {file_path}")
            
            # Remove from metadata
            del self._metadata[name]
            deleted.append(name)
            self.logger.debug(f"Removed checkpoint '{name}' from metadata")
        
        # Save updated metadata
        self._save_metadata()
        
        self.logger.info(f"Successfully cleaned up {len(deleted)} checkpoint(s): {deleted}")
        return deleted

