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
