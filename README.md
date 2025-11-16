# Checkpoint Manager

A Python library for checkpointing data with metadata management. Designed for pipeline libraries where results need to be saved after each task run, enabling resumption of failed or pending tasks.

## Features

- **Flexible Data Storage**: Save Python picklable objects or pandas DataFrames
- **Metadata Management**: Store and retrieve metadata including descriptions, timestamps, and custom data
- **Automatic Type Detection**: Automatically detects pandas DataFrames and saves them as Parquet files
- **YAML Configuration**: Optional YAML configuration file support for easy setup
- **Compression Support**: Optional gzip/bz2 compression for checkpoint files
- **Orphaned File Cleanup**: Automatically validates and removes orphaned files on initialization
- **Easy Cleanup**: Delete individual checkpoints or all checkpoints at once

## Installation

### Basic Installation

```bash
pip install checkpoint-manager
```

### With Optional Dependencies

For additional features, install with optional dependencies:

```bash
# With pandas DataFrame support (using pyarrow - recommended)
pip install checkpoint-manager[pandas]

# With pandas DataFrame support (using fastparquet)
pip install checkpoint-manager[fastparquet]

# With YAML configuration support
pip install checkpoint-manager[yaml]

# With all optional dependencies
pip install checkpoint-manager[pandas,yaml]
```

## Quick Start

```python
from checkpoint_manager import CheckpointManager

# Initialize with default directory (./.checkpoints)
manager = CheckpointManager()

# Or specify a custom directory
manager = CheckpointManager(checkpoint_dir="./my_checkpoints")

# Save a checkpoint
manager.save(
    name="task1_result",
    data=my_data,
    description="Result from task 1",
    custom_metadata={"status": "completed", "task_id": 1}
)

# Load a checkpoint
data, metadata = manager.load("task1_result")
print(f"Data: {data}")
print(f"Metadata: {metadata}")

# List all checkpoints
checkpoints = manager.list_checkpoints()
print(f"Available checkpoints: {checkpoints}")

# Get metadata without loading data
metadata = manager.get_metadata("task1_result")

# Cleanup
manager.cleanup("task1_result")  # Delete specific checkpoint
manager.cleanup("all")  # Delete all checkpoints
```

## Usage Examples

### Saving Python Objects

```python
from checkpoint_manager import CheckpointManager

manager = CheckpointManager()

# Save any picklable Python object
my_dict = {"key": "value", "number": 42}
my_list = [1, 2, 3, 4, 5]

manager.save(
    name="my_dict",
    data=my_dict,
    description="A dictionary checkpoint"
)

manager.save(
    name="my_list",
    data=my_list,
    description="A list checkpoint",
    custom_metadata={"length": len(my_list)}
)
```

### Saving Pandas DataFrames

```python
import pandas as pd
from checkpoint_manager import CheckpointManager

manager = CheckpointManager()

# Create a DataFrame
df = pd.DataFrame({
    "name": ["Alice", "Bob", "Charlie"],
    "age": [25, 30, 35],
    "city": ["New York", "London", "Tokyo"]
})

# Save DataFrame (automatically saved as Parquet)
manager.save(
    name="user_data",
    data=df,
    description="User information DataFrame",
    custom_metadata={"rows": len(df), "columns": list(df.columns)}
)

# Load DataFrame
loaded_df, metadata = manager.load("user_data")
print(loaded_df)
```

**Note**: When saving pandas DataFrames, you must have either `pyarrow` or `fastparquet` installed. The library will raise a `DependencyError` if neither is available.

### YAML Configuration

You can configure CheckpointManager using a YAML file, which is especially useful for pipeline projects with a global configuration file.

#### Standalone Configuration File

Create a `checkpoint_config.yaml` file:

```yaml
checkpoint_dir: "./.checkpoints"
compression:
  enabled: true
  format: "gzip"  # or "bz2"
```

Then use it:

```python
from checkpoint_manager import CheckpointManager

# Load from YAML file
manager = CheckpointManager(config_file="checkpoint_config.yaml")
```

#### Configuration as a Section in a Larger Config

If you have a larger pipeline configuration file, you can load just the checkpoint section:

```yaml
# pipeline_config.yaml
database:
  host: "localhost"
  port: 5432

checkpoint_manager:
  checkpoint_dir: "./.checkpoints"
  compression:
    enabled: true
    format: "gzip"

other_settings:
  # ... other config ...
```

```python
from checkpoint_manager import CheckpointManager, CheckpointManagerConfig

# Load from a section in a larger config file
config = CheckpointManagerConfig.from_yaml_file(
    "pipeline_config.yaml",
    section="checkpoint_manager"
)
manager = CheckpointManager(config=config)
```

#### Programmatic Configuration

You can also create a config object programmatically:

```python
from checkpoint_manager import CheckpointManager, CheckpointManagerConfig

# Create config programmatically
config = CheckpointManagerConfig(
    checkpoint_dir="./my_checkpoints",
    compression_enabled=True,
    compression_format="gzip"
)
manager = CheckpointManager(config=config)

# Or pass parameters directly (overrides config)
manager = CheckpointManager(
    config=config,
    compression_format="bz2"  # Overrides config's gzip setting
)
```

### Compression

Compression can be enabled to reduce disk space usage. Both gzip and bz2 formats are supported.

```python
from checkpoint_manager import CheckpointManager

# Enable compression programmatically
manager = CheckpointManager(
    checkpoint_dir="./checkpoints",
    compression_enabled=True,
    compression_format="gzip"  # or "bz2"
)

# Save with compression
manager.save(name="large_data", data=my_large_object)

# Load compressed checkpoint (automatic decompression)
data, metadata = manager.load("large_data")
```

**Compression behavior:**
- **Pickle files**: Compressed using gzip or bz2 (file extension: `.pkl.gz` or `.pkl.bz2`)
- **Parquet files**: Uses Parquet's built-in compression (gzip or snappy codec, depending on format)
- Compression is transparent - the `load()` method automatically detects and decompresses files

### Pipeline Usage Example

```python
from checkpoint_manager import CheckpointManager

manager = CheckpointManager(checkpoint_dir="./pipeline_checkpoints")

# Simulate pipeline tasks
tasks = [
    {"name": "task1", "status": "pending"},
    {"name": "task2", "status": "pending"},
    {"name": "task3", "status": "pending"},
]

for task in tasks:
    try:
        # Run task
        result = run_task(task["name"])
        
        # Save checkpoint
        manager.save(
            name=task["name"],
            data=result,
            description=f"Result from {task['name']}",
            custom_metadata={"status": "completed", "task_name": task["name"]}
        )
        
        task["status"] = "completed"
    except Exception as e:
        # Save failure checkpoint
        manager.save(
            name=f"{task['name']}_error",
            data={"error": str(e)},
            description=f"Error from {task['name']}",
            custom_metadata={"status": "failed", "task_name": task["name"]}
        )

# On next run, check which tasks are completed
completed_tasks = []
for checkpoint_name in manager.list_checkpoints():
    metadata = manager.get_metadata(checkpoint_name)
    if metadata["custom_metadata"].get("status") == "completed":
        completed_tasks.append(checkpoint_name)

print(f"Completed tasks: {completed_tasks}")
```

## API Reference

### CheckpointManager

#### `__init__(checkpoint_dir: Optional[str] = None, config: Optional[CheckpointManagerConfig] = None, config_file: Optional[str] = None, compression_enabled: Optional[bool] = None, compression_format: Optional[str] = None)`

Initialize the CheckpointManager.

**Parameters:**
- `checkpoint_dir` (str, optional): Directory to store checkpoints. Overrides config if provided. Defaults to `"./.checkpoints"` if no config provided.
- `config` (CheckpointManagerConfig, optional): Configuration object. If provided, other parameters override it.
- `config_file` (str, optional): Path to YAML config file. For backward compatibility. If provided, loads config from file (unless `config` is also provided).
- `compression_enabled` (bool, optional): Whether compression is enabled. Overrides config if provided. Defaults to `False`.
- `compression_format` (str, optional): Compression format - `'gzip'` or `'bz2'`. Overrides config if provided. Defaults to `'gzip'` if compression is enabled.

**Parameter Precedence** (highest to lowest):
1. Individual parameters (`checkpoint_dir`, `compression_enabled`, `compression_format`)
2. `config` parameter
3. `config_file` parameter
4. Defaults

**Note:** On initialization, the manager automatically validates metadata and removes any orphaned files (files without corresponding metadata entries).

**Examples:**

```python
# Simple initialization with default directory
manager = CheckpointManager()

# Custom directory
manager = CheckpointManager(checkpoint_dir="./my_checkpoints")

# With compression
manager = CheckpointManager(
    checkpoint_dir="./checkpoints",
    compression_enabled=True,
    compression_format="gzip"
)

# From YAML file
manager = CheckpointManager(config_file="config.yaml")

# From config object
from checkpoint_manager import CheckpointManagerConfig
config = CheckpointManagerConfig.from_yaml_file("config.yaml", section="checkpoint_manager")
manager = CheckpointManager(config=config)
```

### CheckpointManagerConfig

Configuration class for CheckpointManager.

#### `__init__(checkpoint_dir: str = "./.checkpoints", compression_enabled: bool = False, compression_format: str = "gzip")`

Initialize configuration.

**Parameters:**
- `checkpoint_dir` (str): Directory to store checkpoints. Defaults to `"./.checkpoints"`.
- `compression_enabled` (bool): Whether compression is enabled. Defaults to `False`.
- `compression_format` (str): Compression format - `'gzip'` or `'bz2'`. Defaults to `'gzip'`.

#### `from_yaml_file(path: str, section: Optional[str] = None) -> CheckpointManagerConfig`

Load configuration from a YAML file.

**Parameters:**
- `path` (str): Path to the YAML file.
- `section` (str, optional): Section name to extract from the YAML file (e.g., `'checkpoint_manager'`).

**Returns:**
- `CheckpointManagerConfig`: Configuration instance.

**Raises:**
- `ImportError`: If PyYAML is not installed.
- `FileNotFoundError`: If the YAML file doesn't exist.
- `ValueError`: If the configuration is invalid.

#### `from_yaml_dict(data: Dict[str, Any], section: Optional[str] = None) -> CheckpointManagerConfig`

Load configuration from a YAML dictionary (already parsed).

**Parameters:**
- `data` (Dict[str, Any]): Dictionary containing YAML data.
- `section` (str, optional): Section name to extract from the dictionary.

**Returns:**
- `CheckpointManagerConfig`: Configuration instance.

#### `from_dict(data: Dict[str, Any]) -> CheckpointManagerConfig`

Load configuration from a dictionary.

**Parameters:**
- `data` (Dict[str, Any]): Dictionary containing configuration.

**Returns:**
- `CheckpointManagerConfig`: Configuration instance.

#### `save(name: str, data: Any, description: str = "", custom_metadata: Optional[Dict[str, Any]] = None) -> str`

Save data as a checkpoint.

**Parameters:**
- `name` (str): Name of the checkpoint. If a checkpoint with this name already exists, it will be overwritten.
- `data` (Any): Data to save. Can be any picklable Python object or a pandas DataFrame.
- `description` (str): Description of the checkpoint. Defaults to empty string.
- `custom_metadata` (Dict[str, Any], optional): Custom metadata dictionary. Useful for storing pipeline status, task IDs, etc.

**Returns:**
- `str`: Path to the saved checkpoint file.

**Raises:**
- `DependencyError`: If saving a pandas DataFrame but neither `pyarrow` nor `fastparquet` is installed.
- `CheckpointError`: If saving fails for any reason.

#### `load(name: str) -> Tuple[Any, Dict[str, Any]]`

Load a checkpoint by name.

**Parameters:**
- `name` (str): Name of the checkpoint to load.

**Returns:**
- `Tuple[Any, Dict[str, Any]]`: Tuple containing the loaded data and its metadata.

**Raises:**
- `CheckpointError`: If checkpoint not found or loading fails.

#### `get_metadata(name: str) -> Dict[str, Any]`

Get metadata for a checkpoint without loading the data.

**Parameters:**
- `name` (str): Name of the checkpoint.

**Returns:**
- `Dict[str, Any]`: Metadata dictionary containing:
  - `description`: Checkpoint description
  - `timestamp`: ISO format timestamp when checkpoint was created
  - `custom_metadata`: Custom metadata dictionary
  - `file_path`: Relative path to the data file
  - `data_type`: Either "pandas" or "pickle"
  - `compression_enabled`: Whether compression was used (bool)
  - `compression_format`: Compression format used ("gzip" or "bz2"), or None if not compressed

**Raises:**
- `CheckpointError`: If checkpoint not found.

#### `list_checkpoints() -> List[str]`

List all available checkpoint names.

**Returns:**
- `List[str]`: List of checkpoint names.

#### `cleanup(names: Union[str, List[str], None] = None) -> List[str]`

Delete checkpoint(s).

**Parameters:**
- `names` (Union[str, List[str], None]): Checkpoint name(s) to delete. Can be:
  - `str`: Single checkpoint name
  - `List[str]`: List of checkpoint names
  - `"all"` or `None`: Delete all checkpoints

**Returns:**
- `List[str]`: List of deleted checkpoint names.

**Raises:**
- `CheckpointError`: If a specified checkpoint is not found.

### Exceptions

#### `CheckpointError`

Base exception for checkpoint manager errors.

#### `DependencyError(CheckpointError)`

Raised when required dependencies are missing (e.g., when saving a pandas DataFrame without `pyarrow` or `fastparquet`).

## Storage Structure

The checkpoint manager stores data in the following structure:

```
.checkpoints/
├── metadata.json          # Single JSON file with all checkpoint metadata
├── task1_20240101_120000.pkl
├── task1_20240102_140000.parquet
└── task2_20240101_130000.pkl
```

- **metadata.json**: Contains all checkpoint metadata in a single JSON file
- **Data files**: Named as `{name}_{timestamp}.{extension}` where:
  - `name` is the checkpoint name
  - `timestamp` is in format `YYYYMMDD_HHMMSS`
  - `extension` is:
    - `pkl` for uncompressed pickled objects
    - `pkl.gz` or `pkl.bz2` for compressed pickled objects
    - `parquet` for DataFrames (compression is internal to Parquet format)

## Notes

- When overwriting a checkpoint with the same name, the old file remains on disk but becomes orphaned (not referenced in metadata). These orphaned files are automatically cleaned up on the next initialization.
- The library automatically detects pandas DataFrames and saves them as Parquet files. All other objects are saved using pickle.
- Compression is transparent - compressed checkpoints are automatically decompressed when loading.
- For Parquet files, compression uses Parquet's built-in compression (gzip codec for gzip format, snappy for bz2 format since Parquet doesn't support bz2 directly).
- Metadata is stored in a single JSON file for easy inspection and management.
- The checkpoint directory is created automatically if it doesn't exist.
- YAML configuration requires PyYAML to be installed. Install with `pip install checkpoint-manager[yaml]`.

## License

MIT

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

