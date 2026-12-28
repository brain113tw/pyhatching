"""Tests for the CLI commands against the FakeTriage server."""

import copy
import json
import os

import pytest

import pyhatching
from pyhatching import _cmds
from pyhatching import testing as ft
from pyhatching._args import MAIN_PARSER


# The fake server listens on localhost, make sure no proxy gets in the way.
os.environ["NO_PROXY"] = ",".join(filter(None, (os.environ.get("NO_PROXY"), "127.0.0.1")))
os.environ["no_proxy"] = os.environ["NO_PROXY"]

OTHER_ID = "261031-f6g7h8i9j0"
OTHER_BYTES = b"another fake sample"
MISSING_HASH = "f" * 64


@pytest.fixture
async def samples():
    """Run the samples command against a server that has two samples."""

    async with ft.FakeTriage() as fake:
        fake.samples[OTHER_ID] = {**copy.deepcopy(ft.SAMPLE), "id": OTHER_ID}
        fake.files[OTHER_ID] = OTHER_BYTES
        fake.overviews[OTHER_ID] = copy.deepcopy(ft.OVERVIEW)
        fake.overviews[OTHER_ID]["sample"] = {"id": OTHER_ID}

        async with pyhatching.PyHatchingClient(fake.apikey, url=fake.url) as client:
            async def run(*argv):
                args = MAIN_PARSER.parse_args(["samples", *map(str, argv)])
                await _cmds.do_samples(client, args)
            yield run


def files(path):
    """The name and contents of every file in a dir."""

    return {file.name: file.read_bytes() for file in path.iterdir()}


@pytest.mark.parametrize("argv", [
    ("-s", ft.SAMPLE_SHA256, OTHER_ID),
    ("-s", ft.SAMPLE_SHA256, "-s", OTHER_ID),
])
async def test_samples_info(samples, capsys, argv):
    await samples("info", *argv)

    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2
    assert ft.SAMPLE_ID in lines[0] and OTHER_ID in lines[1]


async def test_samples_download(samples, tmp_path, capsys):
    await samples("download", "-s", ft.SAMPLE_SHA256, OTHER_ID, "-p", tmp_path)

    assert files(tmp_path) == {ft.SAMPLE_SHA256: ft.SAMPLE_BYTES, OTHER_ID: OTHER_BYTES}
    assert capsys.readouterr().out == ""


async def test_samples_report(samples, tmp_path, capsys):
    await samples("report", "-s", ft.SAMPLE_SHA256, OTHER_ID, "-p", tmp_path)

    reports = {name: json.loads(report) for name, report in files(tmp_path).items()}
    assert set(reports) == {f"{ft.SAMPLE_SHA256}.json", f"{OTHER_ID}.json"}
    assert reports[f"{ft.SAMPLE_SHA256}.json"]["sample"]["id"] == ft.SAMPLE_ID
    assert reports[f"{OTHER_ID}.json"]["sample"]["id"] == OTHER_ID
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("action", ["download", "report"])
async def test_samples_path(samples, tmp_path, capsys, action):
    # A single sample can be saved to a file.
    await samples(action, "-s", OTHER_ID, "-p", tmp_path / "file")
    assert set(files(tmp_path)) == {"file"}
    assert capsys.readouterr().out == ""

    # Multiple samples would overwrite each other.
    await samples(action, "-s", OTHER_ID, ft.SAMPLE_ID, "-p", tmp_path / "other")
    assert set(files(tmp_path)) == {"file"}
    assert "must be an existing dir" in capsys.readouterr().out


async def test_samples_path_ssdeep(samples, tmp_path):
    await samples("download", "-s", ft.SAMPLE_SSDEEP, "-p", tmp_path)

    assert files(tmp_path) == {"3_abcdefgh_ijklmnop": ft.SAMPLE_BYTES}
    assert _cmds.sample_path(tmp_path, "3:a/b:c+d", ".json") == tmp_path / "3_a_b_c+d.json"


@pytest.mark.parametrize("action", ["info", "download", "report"])
async def test_samples_missing(samples, tmp_path, capsys, action):
    path = () if action == "info" else ("-p", tmp_path)
    await samples(action, "-s", "nosuchid", MISSING_HASH, OTHER_ID, *path)

    lines = capsys.readouterr().out.splitlines()
    assert "nosuchid" in lines[0] and MISSING_HASH in lines[1]
    if action == "info":
        assert OTHER_ID in lines[2]
    else:
        assert len(files(tmp_path)) == 1


@pytest.mark.parametrize("argv", [
    ("info",),
    ("download", "-p", "file"),
    ("download", "-s", ft.SAMPLE_ID),
    ("report", "-p", "file"),
])
async def test_samples_required(samples, capsys, argv):
    with pytest.raises(SystemExit):
        await samples(*argv)
    assert "arguments are required" in capsys.readouterr().err
