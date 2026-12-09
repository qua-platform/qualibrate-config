from pathlib import Path

import pytest
from pydantic_core import ValidationError

from qualibrate_config.models.base.config_base import BaseConfig


class ListConfig(BaseConfig):
    base: str
    folders: list[str] = []
    paths: list[Path] = []
    mixed: list[str | int] = []
    anything: list = []


def _config(**fields):
    return ListConfig({"base": "/root", **fields})


def test_list_default_is_empty():
    assert _config().folders == []


def test_list_default_is_not_shared_between_instances():
    first = _config()
    first.folders.append("/a")
    assert _config().folders == []


def test_list_is_copied_from_input():
    folders = ["/a"]
    config = _config(folders=folders)
    folders.append("/b")
    assert config.folders == ["/a"]


def test_list_of_str_accepted():
    assert _config(folders=["/a", "~/b"]).folders == ["/a", "~/b"]


def test_list_item_wrong_type_raises():
    with pytest.raises(
        ValueError, match="Field 'folders/1' expects str, got int."
    ):
        _config(folders=["/a", 5])


def test_list_not_a_list_raises():
    with pytest.raises(ValidationError, match="value must be list, got str"):
        _config(folders="/a")


def test_list_items_are_converted():
    assert _config(paths=["/a", "/b"]).paths == [Path("/a"), Path("/b")]


def test_list_of_union_items():
    assert _config(mixed=["a", 1]).mixed == ["a", 1]
    with pytest.raises(ValueError, match="Field 'mixed/0' expects one of"):
        _config(mixed=[1.5])


def test_bare_list_accepts_any_items():
    assert _config(anything=["a", 1, None]).anything == ["a", 1, None]


def test_list_assignment_is_validated():
    config = _config()
    config.folders = ["/a"]
    assert config.folders == ["/a"]
    with pytest.raises(ValueError, match="Field 'folders/0' expects str"):
        config.folders = [1]


def test_list_references_resolved_on_read():
    config = _config(folders=["${#/base}/utils", "/abs"])
    assert config.folders == ["/root/utils", "/abs"]


def test_list_references_kept_on_serialize():
    config = _config(folders=["${#/base}/utils", "/abs"])
    assert config.serialize()["folders"] == ["${#/base}/utils", "/abs"]
