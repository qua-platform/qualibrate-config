import pytest
from pydantic import ValidationError

from qualibrate_config.models import CalibrationLibraryConfig


def _config(**extra):
    return CalibrationLibraryConfig(
        {
            "folder": "/calibrations",
            "resolver": "qualibrate.QualibrationLibrary",
            **extra,
        }
    )


def test_additional_watch_folders_defaults_to_empty():
    assert _config().additional_watch_folders == []


def test_additional_watch_folders_from_config():
    config = _config(additional_watch_folders=["/shared/utils", "~/helpers"])
    assert config.additional_watch_folders == ["/shared/utils", "~/helpers"]
    assert config.serialize()["additional_watch_folders"] == [
        "/shared/utils",
        "~/helpers",
    ]


def test_additional_watch_folders_default_is_not_shared():
    first = _config()
    first.additional_watch_folders.append("/leaked")
    assert _config().additional_watch_folders == []
    assert CalibrationLibraryConfig.additional_watch_folders == []


def test_additional_watch_folders_input_list_is_copied():
    folders = ["/shared/utils"]
    config = _config(additional_watch_folders=folders)
    folders.append("/later")
    assert config.additional_watch_folders == ["/shared/utils"]


def test_additional_watch_folders_rejects_non_list():
    with pytest.raises(ValidationError) as exc_info:
        _config(additional_watch_folders="/shared/utils")
    (error,) = exc_info.value.errors()
    assert error["type"] == "list_type"
    assert error["loc"][-1] == "additional_watch_folders"
