"""Regression checks for deployment and failure handling."""
import json
import lzma

import pytest

from gistlink import cli, codec, compress, container
from gistlink.commands import PersistentReplayGuard, ReplayStateError


def test_corrupt_compression_is_not_returned_as_data():
    stream = compress.compress(b"unchanged text " * 100, "IMAGE")
    with pytest.raises(lzma.LZMAError):
        compress.decompress(stream[:10] + b"not lzma")


@pytest.mark.parametrize("kind", ["TEXT", "IMAGE"])
def test_exact_transforms_check_declared_length(kind):
    stream = bytearray(compress.compress(b"nominal satellite " * 100, kind))
    stream[4:8] = (1).to_bytes(4, "little")
    with pytest.raises(ValueError, match="header declares"):
        compress.decompress(bytes(stream))


@pytest.mark.parametrize("version", [0, 1, 5, 255])
def test_future_container_versions_are_rejected(version):
    stream = bytearray(compress.compress(b"hello"))
    stream[2] = version
    with pytest.raises(ValueError, match="version"):
        compress.decompress(bytes(stream))


@pytest.mark.parametrize("offset,value", [(0, 0), (2, 0), (2, 255), (10, 0), (10, 255)])
def test_invalid_header_returns_a_decode_error(offset, value):
    stream = codec.pack_text_message("hello")
    atoms = []
    for atom in container.parse_atoms(stream):
        payload = bytearray(atom.payload)
        if atom.atom_type == container.HEADER_GIST:
            payload[offset] = value
        atoms.append(container.make_atom(*atom[:4], bytes(payload)))
    result = codec.unpack_stream(b"".join(atoms))
    assert result["complete"] is False
    assert "invalid" in result["error"]


@pytest.mark.parametrize("command", ["unpack", "unpack-file", "unpack-voice"])
def test_cli_reports_failed_recovery(command, tmp_path):
    source = tmp_path / "invalid.bin"
    source.write_bytes(b"invalid")
    args = [command, str(source)]
    if command == "unpack-voice":
        args.append(str(tmp_path / "out.wav"))
    assert cli.main(args) == 1


def test_atomic_output_preserves_old_file_on_failure(tmp_path, monkeypatch):
    target = tmp_path / "received.bin"
    target.write_bytes(b"keep")

    def fail(*args):
        raise OSError("disk error")

    monkeypatch.setattr(cli.os, "replace", fail)
    with pytest.raises(OSError):
        cli.write_bin(target, b"replacement")
    assert target.read_bytes() == b"keep"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["received.bin"]


@pytest.mark.parametrize("state", [
    {"version": 99, "links": {}},
    {"version": True, "links": {}},
    {"version": 1, "links": []},
    {"version": 1, "links": {"default": -2}},
    {"version": 1, "links": {"default": 2**32}},
])
def test_replay_state_is_validated(tmp_path, state):
    path = tmp_path / "state.json"
    path.write_text(json.dumps(state))
    with pytest.raises(ReplayStateError):
        PersistentReplayGuard(path)


def test_require_existing_also_requires_the_link(tmp_path):
    path = tmp_path / "state.json"
    PersistentReplayGuard(path, "first").validate(1)
    with pytest.raises(ReplayStateError):
        PersistentReplayGuard(path, "typo", require_existing=True)


def test_directory_sync_failure_refuses_acceptance(tmp_path, monkeypatch):
    guard = PersistentReplayGuard(tmp_path / "state.json")

    def fail(*args):
        raise OSError("sync failed")

    monkeypatch.setattr(PersistentReplayGuard, "_fsync_directory", fail)
    with pytest.raises(ReplayStateError):
        guard.validate(1)
    assert guard.last_accepted == -1


def test_rust_preserves_irregular_case():
    import gistlink_native as native

    if not hasattr(native, "compress_text"):
        pytest.skip("native extension not installed")
    text = b"sAtElLiTe NOMinal Battery nominal " * 50
    assert native.decompress_text(native.compress_text(text)) == text
    assert compress.decompress(compress.compress(text, "TEXT")) == text


def test_native_empty_telemetry_raises_instead_of_panicking():
    import gistlink_native as native

    if not hasattr(native, "compress_telemetry"):
        pytest.skip("native extension not installed")
    with pytest.raises(ValueError):
        native.compress_telemetry(b"", 1)
    with pytest.raises(ValueError):
        native.decompress_telemetry(b"", 0, 1)


def test_header_version_is_part_of_majority_vote():
    atoms = container.parse_atoms(codec.pack_text_message("hello"))
    last_header = max(i for i, a in enumerate(atoms)
                      if a.atom_type == container.HEADER_GIST)
    wire = []
    for i, atom in enumerate(atoms):
        version = 99 if i == last_header else atom.version
        wire.append(container.make_atom(*atom[:5], version_flags=version))
    assert codec.unpack_stream(b"".join(wire))["complete"] is True


def test_native_license_matches_original():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    if not (root / "gistlink_native").is_dir():
        pytest.skip("native sources are not part of the core distribution")
    assert (root / "gistlink_native/LICENSE").read_bytes() == (root / "LICENSE").read_bytes()


@pytest.mark.parametrize("loss", ["-0.1", "1.1", "nan"])
def test_simulator_refuses_invalid_loss(loss, tmp_path):
    source = tmp_path / "source.bin"
    output = tmp_path / "output.bin"
    source.write_bytes(b"x" * 32)
    assert cli.main(["simulate", str(source), str(output), "--drop", loss]) == 1
    assert not output.exists()
