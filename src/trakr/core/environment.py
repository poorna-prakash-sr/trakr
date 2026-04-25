import sys
from importlib.metadata import distributions


def capture_environment() -> dict:
    """Return Python version and installed package versions."""
    python_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"

    packages = {}
    for dist in distributions():
        name = dist.metadata["Name"]
        version = dist.metadata["Version"]
        packages[name] = version

    return {
        "python": python_version,
        "packages": dict(sorted(packages.items())),
    }
