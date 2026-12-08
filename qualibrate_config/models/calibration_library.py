from pathlib import Path

from qualibrate_config.models.base.config_base import BaseConfig
from qualibrate_config.models.base.importable import Importable

__all__ = ["CalibrationLibraryConfig"]


class CalibrationLibraryConfig(BaseConfig):
    folder: Path

    resolver: Importable

    # Extra directories the library file watcher monitors in addition to
    # ``folder`` (e.g. shared helper packages imported by calibration nodes).
    # Items are kept as given in the config (BaseConfig doesn't convert list
    # items), so consumers should wrap them in ``Path``.
    additional_watch_folders: list[Path] = []
