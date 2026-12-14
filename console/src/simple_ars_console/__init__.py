"""simple-ars-console: runs simple-ars classes without a terminal."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("simple-ars-console")
except PackageNotFoundError:
    __version__ = "unknown"

MIN_CORE_VERSION = "1.6.0"
