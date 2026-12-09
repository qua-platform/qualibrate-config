import shutil
from collections.abc import Iterable, Mapping, Sequence
from copy import deepcopy
from pathlib import Path
from typing import Any

import jsonpatch
import tomli_w
from click import Context

from qualibrate_config.core.content import get_config_file_content
from qualibrate_config.core.from_sources import qualibrate_config_from_sources
from qualibrate_config.core.project.p_list import list_projects
from qualibrate_config.core.project.path import (
    get_project_config_path,
    get_project_path,
)
from qualibrate_config.models import (
    DatabaseStateConfig,
    DBConfig,
    PathSerializer,
    QualibrateTopLevelConfig,
)
from qualibrate_config.validation import validate_version_and_migrate_if_needed
from qualibrate_config.vars import (
    QUALIBRATE_CONFIG_KEY,
    QUAM_CONFIG_KEY,
    QUAM_STATE_PATH_CONFIG_KEY,
)


def jsonpatch_to_dict(patch: jsonpatch.JsonPatch) -> dict[str, Any]:
    d: dict[str, Any] = dict()
    # Allow both REPLACE and ADD operations to support optional features
    # REPLACE: modifying existing values (e.g., changing storage location)
    # ADD: adding new optional fields (e.g., database, calibration_library)
    relevant_ops = filter(
        lambda op: isinstance(
            op, (jsonpatch.ReplaceOperation, jsonpatch.AddOperation)
        ),
        patch._ops,
    )
    for op in relevant_ops:
        path_ = d
        for part in op.pointer.parts[:-1]:
            if part not in path_:
                path_[part] = {}
            path_ = path_[part]
        path_[op.key] = op.operation["value"]
    return d


def _fill_path(
    config: dict[str, Any], path: Iterable[str], key: str, value: Path | None
) -> None:
    if value is None:
        return
    c_item = config
    for p in path:
        c_item = c_item.setdefault(p, {})
    c_item[key] = PathSerializer.serialize_path(value)


def fill_project_quam_state_path(
    common_config: dict[str, Any], quam_state_path: Path | None
) -> None:
    _fill_path(
        common_config,
        [QUAM_CONFIG_KEY],
        QUAM_STATE_PATH_CONFIG_KEY,
        quam_state_path,
    )


def fill_project_storage_location(
    common_config: dict[str, Any], storage_location: Path | None
) -> None:
    _fill_path(
        common_config,
        [QUALIBRATE_CONFIG_KEY, "storage"],
        "location",
        storage_location,
    )


def fill_project_calibration_library_folder(
    common_config: dict[str, Any], calibration_library_folder: Path | None
) -> None:
    _fill_path(
        common_config,
        [QUALIBRATE_CONFIG_KEY, "calibration_library"],
        "folder",
        calibration_library_folder,
    )


def after_create_project(
    storage_location: Path | None,
    quam_state_path: Path | None,
) -> None:
    if storage_location:
        storage_location.mkdir(parents=True, exist_ok=True)
    if quam_state_path:
        quam_state_path.mkdir(parents=True, exist_ok=True)


def create_project_config_file(
    qualibrate_path: Path,
    project_name: str,
    config_overrides: Mapping[str, Any] | None = None,
) -> None:
    config_filepath = get_project_config_path(qualibrate_path, project_name)
    config_filepath.parent.mkdir(parents=True, exist_ok=True)
    if config_overrides:
        with config_filepath.open("wb") as f_out:
            tomli_w.dump(config_overrides, f_out)
    else:
        config_filepath.touch()


def rollback_project_creation(
    qualibrate_path: Path,
    project_name: str,
    storage_path: Path | None,
    quam_state_path: Path | None,
) -> None:
    project_path = get_project_path(qualibrate_path, project_name)
    for p in (project_path, storage_path, quam_state_path):
        if p and p.is_dir():
            shutil.rmtree(p)


def config_for_project_from_context(
    common_config: dict[str, Any],
    storage_location: Path | None,
    calibration_library_folder: Path | None,
    quam_state_path: Path | None,
    database: DBConfig | None,
    database_state: DatabaseStateConfig | None,
    context: Context | None,
) -> dict[str, Any]:
    if context is None:
        raise ValueError("Context isn't passed.")
    q_config = common_config.get(QUALIBRATE_CONFIG_KEY, {})
    required_subconfigs = ("storage",)
    optional_subconfigs = (
        ("calibration_library",)
        if (
            calibration_library_folder
            or q_config.get("calibration_library") is not None
        )
        else tuple()
    )
    q_config = qualibrate_config_from_sources(
        context,
        q_config,
        required_subconfigs,
        optional_subconfigs,
    )
    if (
        calibration_library_folder is not None
        and q_config.get("calibration_library", {}).get("resolver") is None
    ):
        raise ValueError(
            "Calibration library folder can't be specified without a resolver."
        )
    qs = QualibrateTopLevelConfig({QUALIBRATE_CONFIG_KEY: q_config})
    common_config.update(qs.serialize())
    fill_project_quam_state_path(common_config, quam_state_path)
    fill_project_database(common_config, database)
    fill_project_database_state(common_config, database_state)
    return common_config


def validate_additional_watch_folders(
    additional_watch_folders: Sequence[str | Path] | None,
    *calibration_library_sections: Mapping[str, Any] | None,
) -> list[str] | None:
    """Check ``additional_watch_folders`` and return them as strings.

    ``calibration_library_sections`` are the calibration library tables the
    project resolves to (project and global); one of them must set ``folder``,
    otherwise the written section wouldn't load.
    """
    if additional_watch_folders is None:
        return None
    if isinstance(additional_watch_folders, (str, Path)):
        raise ValueError(
            "additional_watch_folders must be a list of paths, "
            "not a single path."
        )
    folders = [
        PathSerializer.serialize_path(folder)
        if isinstance(folder, Path)
        else folder
        for folder in additional_watch_folders
    ]
    if any(
        not isinstance(folder, str) or not folder.strip() for folder in folders
    ):
        raise ValueError("additional_watch_folders can't contain empty paths.")
    if not any(
        section and section.get("folder")
        for section in calibration_library_sections
    ):
        raise ValueError(
            "additional_watch_folders requires a calibration library folder."
        )
    return folders


def fill_project_additional_watch_folders(
    project_config: dict[str, Any], additional_watch_folders: list[str] | None
) -> None:
    """Set the list on the project config as a whole.

    Applied after diffing against the global config: jsonpatch diffs lists per
    index, which ``jsonpatch_to_dict`` can't turn back into a list.
    """
    if additional_watch_folders is None:
        return
    q_config = project_config.setdefault(QUALIBRATE_CONFIG_KEY, {})
    q_config.setdefault("calibration_library", {})[
        "additional_watch_folders"
    ] = additional_watch_folders


def fill_project_database(
    common_config: dict[str, Any], database: DBConfig | None
) -> None:
    if database is None:
        return
    q_config = common_config.setdefault(QUALIBRATE_CONFIG_KEY, {})
    db_fields = {
        "host": database.host,
        "port": database.port,
        "database": database.database,
        "username": database.username,
        "password": database.password,
    }
    # TOML has no null: optional credentials are omitted, not written as None.
    q_config["database"] = {k: v for k, v in db_fields.items() if v is not None}


def fill_project_database_state(
    common_config: dict[str, Any], database_state: DatabaseStateConfig | None
) -> None:
    if database_state is None:
        return
    q_config = common_config.setdefault(QUALIBRATE_CONFIG_KEY, {})
    q_config["database_state"] = {
        "is_connected": database_state.is_connected,
    }


def config_for_project_from_args(
    common_config: dict[str, Any],
    storage_location: Path | None,
    calibration_library_folder: Path | None,
    quam_state_path: Path | None,
    database: DBConfig | None,
    database_state: DatabaseStateConfig | None,
    context: Context | None,
) -> dict[str, Any]:
    if context is not None:
        raise ValueError("Context is passed.")
    fill_project_storage_location(common_config, storage_location)
    fill_project_calibration_library_folder(
        common_config, calibration_library_folder
    )
    fill_project_quam_state_path(common_config, quam_state_path)
    fill_project_database(common_config, database)
    fill_project_database_state(common_config, database_state)
    return common_config


def create_project(
    config_path: Path,
    name: str,
    storage_location: Path | None,
    calibration_library_folder: Path | None,
    quam_state_path: Path | None,
    database: DBConfig | None = None,
    database_state: DatabaseStateConfig | None = None,
    ctx: Context | None = None,
    *,
    additional_watch_folders: Sequence[str | Path] | None = None,
) -> None:
    qualibrate_path = config_path.parent
    try:
        projects = list_projects(qualibrate_path)
    except NotADirectoryError:
        pass
    else:
        if name in projects:
            raise ValueError(f"Project '{name}' already exists.")
    common_config, config_file = get_config_file_content(config_path)
    common_config, config_file = validate_version_and_migrate_if_needed(
        common_config, config_file
    )
    old_config = deepcopy(common_config)
    config_for_project = (
        config_for_project_from_context if ctx else config_for_project_from_args
    )
    common_config = config_for_project(
        common_config,
        storage_location,
        calibration_library_folder,
        quam_state_path,
        database,
        database_state,
        ctx,
    )
    patches = jsonpatch.make_patch(old_config, common_config)
    project_config = jsonpatch_to_dict(patches)
    fill_project_additional_watch_folders(
        project_config,
        validate_additional_watch_folders(
            additional_watch_folders,
            common_config.get(QUALIBRATE_CONFIG_KEY, {}).get(
                "calibration_library"
            ),
        ),
    )
    try:
        create_project_config_file(qualibrate_path, name, project_config)
        after_create_project(storage_location, quam_state_path)
    except Exception as exc:
        rollback_project_creation(
            qualibrate_path, name, storage_location, quam_state_path
        )
        raise ValueError(f"Project creation failed. {exc}") from exc
