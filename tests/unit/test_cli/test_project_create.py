import sys
from pathlib import Path

from click.testing import CliRunner

if sys.version_info[:2] < (3, 11):
    import tomli as tomllib  # type: ignore[unused-ignore,import-not-found]
else:
    import tomllib

from qualibrate_config.cli.project.commands.create import create_command
from qualibrate_config.core.project.path import get_project_config_path


def test_create_with_additional_watch_folders(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        f'[qualibrate.storage]\nlocation = "{tmp_path / "storage"}"\n'
        "\n[qualibrate.calibration_library]\n"
        f'folder = "{tmp_path / "calibrations"}"\n'
        'resolver = "qualibrate.QualibrationLibrary"\n'
    )
    shared = tmp_path / "shared"
    helpers = tmp_path / "helpers"

    result = CliRunner().invoke(
        create_command,
        [
            "proj",
            "--config-path",
            str(config_path),
            "--additional-watch-folder",
            str(shared),
            "--additional-watch-folder",
            str(helpers),
            "--yes",
        ],
    )

    assert result.exit_code == 0, result.output
    project_config = tomllib.loads(
        get_project_config_path(tmp_path, "proj").read_text()
    )
    assert project_config["qualibrate"]["calibration_library"][
        "additional_watch_folders"
    ] == [str(shared.resolve()), str(helpers.resolve())]
