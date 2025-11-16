"""Checkpoint Manager - Main class for managing checkpoints."""

import gzip
import bz2
import json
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
        compression_format: Optional[str] = None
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
        
        Note:
            Parameter precedence (highest to lowest):
            1. Individual parameters (checkpoint_dir, compression_enabled, compression_format)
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
        
        # Validate compression format
        if final_compression_format not in ("gzip", "bz2"):
            raise ValueError(f"compression_format must be 'gzip' or 'bz2', got '{final_compression_format}'")
        
        self.checkpoint_dir = Path(final_checkpoint_dir).resolve()
        self.metadata_path = self.checkpoint_dir / self.METADATA_FILE
        self.compression_enabled = final_compression_enabled
        self.compression_format = final_compression_format
        
        # Create checkpoint directory if it doesn't exist
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize or load metadata
        self._metadata = self._load_metadata()
        
        # Validate and remove orphaned files on initialization
        self._validate_and_cleanup_orphaned_files()
    
    def _load_metadata(self) -> Dict[str, Dict[str, Any]]:
        """Load metadata from JSON file, creating empty dict if file doesn't exist."""
        if self.metadata_path.exists():
            try:
                with open(self.metadata_path, 'r') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                raise CheckpointError(f"Failed to load metadata file: {e}")
        return {}
    
    def _save_metadata(self):
        """Save metadata to JSON file."""
        try:
            with open(self.metadata_path, 'w') as f:
                json.dump(self._metadata, f, indent=2)
        except IOError as e:
            raise CheckpointError(f"Failed to save metadata file: {e}")
    
    def _validate_and_cleanup_orphaned_files(self):
        """Validate metadata and remove orphaned files (files without metadata entries)."""
        if not self.checkpoint_dir.exists():
            return
        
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
        
        # Remove orphaned files
        for orphaned_file in orphaned_files:
            orphaned_path = self.checkpoint_dir / orphaned_file
            try:
                orphaned_path.unlink()
            except OSError as e:
                # Log but don't fail on cleanup errors
                pass
    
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
        try:
            import pyarrow
        except ImportError:
            try:
                import fastparquet
            except ImportError:
                raise DependencyError(
                    "pandas DataFrame detected but neither 'pyarrow' nor 'fastparquet' "
                    "is installed. Please install one of them: "
                    "pip install pyarrow  or  pip install fastparquet"
                )
    
    def _save_as_parquet(self, df: Any, file_path: Path):
        """Save pandas DataFrame as parquet file with optional compression."""
        self._check_parquet_dependencies()
        try:
            import pandas as pd
            
            # Map compression format to parquet compression codec
            if self.compression_enabled:
                # Map gzip/bz2 to parquet compression
                # Parquet supports: snappy, gzip, brotli, lz4, zstd
                # We'll use 'gzip' for gzip format, and 'snappy' as fallback for bz2
                # (parquet doesn't support bz2 directly, but we can use snappy which is fast)
                compression_codec = 'gzip' if self.compression_format == 'gzip' else 'snappy'
            else:
                compression_codec = None
            
            df.to_parquet(file_path, engine='auto', compression=compression_codec)
        except Exception as e:
            raise CheckpointError(f"Failed to save DataFrame as parquet: {e}")
    
    def _save_as_pickle(self, obj: Any, file_path: Path):
        """Save object as pickle file with optional compression."""
        try:
            if self.compression_enabled:
                if self.compression_format == 'gzip':
                    with gzip.open(file_path, 'wb') as f:
                        pickle.dump(obj, f)
                else:  # bz2
                    with bz2.open(file_path, 'wb') as f:
                        pickle.dump(obj, f)
            else:
                with open(file_path, 'wb') as f:
                    pickle.dump(obj, f)
        except Exception as e:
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
        if custom_metadata is None:
            custom_metadata = {}
        
        # Determine data type and file extension
        is_dataframe = self._is_pandas_dataframe(data)
        data_type = "pandas" if is_dataframe else "pickle"
        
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
        if name not in self._metadata:
            raise CheckpointError(f"Checkpoint '{name}' not found")
        
        metadata = self._metadata[name]
        file_path = self.checkpoint_dir / metadata['file_path']
        
        if not file_path.exists():
            raise CheckpointError(f"Checkpoint file not found: {file_path}")
        
        # Load data based on type
        data_type = metadata.get('data_type', 'pickle')
        compression_enabled = metadata.get('compression_enabled', False)
        compression_format = metadata.get('compression_format')
        
        if data_type == 'pandas':
            try:
                import pandas as pd
                data = pd.read_parquet(file_path)
            except Exception as e:
                raise CheckpointError(f"Failed to load parquet file: {e}")
        else:
            try:
                # Check if file is compressed by extension or metadata
                file_ext = file_path.suffix
                is_compressed = compression_enabled or file_ext in ('.gz', '.bz2')
                
                if is_compressed:
                    # Determine compression format from extension or metadata
                    if file_ext == '.gz' or compression_format == 'gzip':
                        with gzip.open(file_path, 'rb') as f:
                            data = pickle.load(f)
                    elif file_ext == '.bz2' or compression_format == 'bz2':
                        with bz2.open(file_path, 'rb') as f:
                            data = pickle.load(f)
                    else:
                        # Fallback: try to detect from extension
                        if file_path.suffixes[-1] == '.gz':
                            with gzip.open(file_path, 'rb') as f:
                                data = pickle.load(f)
                        elif file_path.suffixes[-1] == '.bz2':
                            with bz2.open(file_path, 'rb') as f:
                                data = pickle.load(f)
                        else:
                            # Default to uncompressed
                            with open(file_path, 'rb') as f:
                                data = pickle.load(f)
                else:
                    with open(file_path, 'rb') as f:
                        data = pickle.load(f)
            except Exception as e:
                raise CheckpointError(f"Failed to load pickle file: {e}")
        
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
        if name not in self._metadata:
            raise CheckpointError(f"Checkpoint '{name}' not found")
        
        return self._metadata[name].copy()
    
    def list_checkpoints(self) -> List[str]:
        """
        List all available checkpoint names.
        
        Returns:
            List of checkpoint names
        """
        return list(self._metadata.keys())
    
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
        elif isinstance(names, str):
            names_to_delete = [names]
        else:
            names_to_delete = names
        
        deleted = []
        
        for name in names_to_delete:
            if name not in self._metadata:
                raise CheckpointError(f"Checkpoint '{name}' not found")
            
            # Get file path from metadata
            file_path = self.checkpoint_dir / self._metadata[name]['file_path']
            
            # Delete data file
            if file_path.exists():
                try:
                    file_path.unlink()
                except OSError as e:
                    raise CheckpointError(f"Failed to delete checkpoint file: {e}")
            
            # Remove from metadata
            del self._metadata[name]
            deleted.append(name)
        
        # Save updated metadata
        self._save_metadata()
        
        return deleted

