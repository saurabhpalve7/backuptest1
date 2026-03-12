"""Path validation utilities for security."""
import os
from pathlib import Path
from typing import Optional


class PathValidationError(ValueError):
    """Raised when path validation fails."""
    pass


def validate_input_path(
    path: str,
    allowed_base_dirs: Optional[list[str]] = None,
    must_exist: bool = True,
    allowed_extensions: Optional[list[str]] = None
) -> Path:
    """
    Validate that a file path is safe and meets requirements.
    
    Args:
        path: Path to validate
        allowed_base_dirs: List of allowed base directories (prevents path traversal)
        must_exist: Whether the path must exist
        allowed_extensions: List of allowed file extensions (e.g., ['.json', '.xml'])
        
    Returns:
        Validated absolute Path object
        
    Raises:
        PathValidationError: If validation fails
    """
    if not path:
        raise PathValidationError("Path cannot be empty")
    
    # Convert to absolute path
    abs_path = Path(path).resolve()
    
    # Check existence
    if must_exist and not abs_path.exists():
        raise PathValidationError(f"Path does not exist: {abs_path}")
    
    # Check if it's within allowed directories (prevent path traversal)
    if allowed_base_dirs:
        allowed = False
        for base_dir in allowed_base_dirs:
            base_path = Path(base_dir).resolve()
            try:
                abs_path.relative_to(base_path)
                allowed = True
                break
            except ValueError:
                continue
        
        if not allowed:
            raise PathValidationError(
                f"Path {abs_path} is not within allowed directories: {allowed_base_dirs}"
            )
    
    # Check file extension
    if allowed_extensions and abs_path.suffix not in allowed_extensions:
        raise PathValidationError(
            f"File extension {abs_path.suffix} not in allowed list: {allowed_extensions}"
        )
    
    return abs_path


def ensure_output_dir(path: str) -> Path:
    """
    Ensure output directory exists, creating it if necessary.
    
    Args:
        path: Directory path
        
    Returns:
        Absolute Path object
    """
    dir_path = Path(path).resolve()
    dir_path.mkdir(parents=True, exist_ok=True)
    return dir_path
