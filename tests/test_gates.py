"""Receiver budgets, real Codec2, replay writers and independent packet parsing."""
import lzma
import os
import struct
import zlib

import pytest

from gistlink import cli, codec, compress, container
from gistlink.commands import CommandAuthError, PersistentReplayGuard, ReplayStateError
from gistlink.limits import DecodeLimitError, MAX_INPUT_BYTES, MAX_OUTPUT_BYTES, entropy_decode


@pytest.mark.parametrize("coder,encode", [(0, lzma.compress), (1, zlib.compress)])
def test_entropy_budget_is_enforced_during_decode(coder, encode):
    assert entropy_decode(encode(b"x" * 64), coder, 64) == b"x" * 64
    with pytest.raises(DecodeLimitError):
        entropy_decode(encode(b"x" * 65), coder, 64)
    with pytest.raises(ValueError):
        entropy_decode(encode(b"hello")[:-1], coder, 64)


def test_zstd_known_and_unknown_sizes_are_bounded():
    zstd = pytest.importorskip("zstandard")
    for known_size in (True, False):
        encoder = zstd.ZstdCompressor(write_content_size=known_size)
        assert entropy_decode(encoder.compress(b"x" * 64), 2, 64) == b"x" * 64
        with pytest.raises((DecodeLimitError, zstd.ZstdError)):
            entropy_decode(encoder.compress(b"x" * 65), 2, 64)
        with pytest.raises(zstd.ZstdError):
            entropy_decode(encoder.compress(b"hello")[:-1], 2, 64)


def test_wire_lengths_are_checked_before_transform_allocation():
    stream = b"GL\x03\x04" + (MAX_OUTPUT_BYTES + 1).to_bytes(4, "little") + b"\0\2"
    with pytest.raises(DecodeLimitError):
        compress.decompress(stream)
    with pytest.raises(DecodeLimitError):
        container.parse_atoms(b"x" * (MAX_INPUT_BYTES + 1))
    assert not codec.unpack_stream(b"x" * (MAX_INPUT_BYTES + 1))["complete"]


def test_fountain_work_and_time_budgets(monkeypatch):
    from gistlink import fountain, limits

    blocks = [b"x" * 16] * 20
    packets = fountain.lt_encode_blocks(blocks, 1, 60)
    monkeypatch.setattr(fountain, "MAX_FOUNTAIN_EDGES", 1)
    with pytest.raises(DecodeLimitError, match="edge"):
        fountain.lt_decode_blocks(packets, 20, 16)
    monkeypatch.setattr(fountain, "MAX_FOUNTAIN_EDGES", 10000)
    monkeypatch.setattr(limits, "MAX_FOUNTAIN_WORK", 0)
    with pytest.raises(DecodeLimitError, match="work/time"):
        fountain.lt_decode_blocks(packets, 20, 16)
    monkeypatch.setattr(limits, "MAX_FOUNTAIN_WORK", 10000)
    monkeypatch.setattr(limits, "MAX_DECODE_SECONDS", -1)
    with pytest.raises(DecodeLimitError, match="work/time"):
        fountain.lt_decode_blocks(packets, 20, 16)


def test_stale_guard_cannot_overwrite_newer_state(tmp_path):
    path = tmp_path / "state.json"
    first, stale = PersistentReplayGuard(path), PersistentReplayGuard(path)
    first.validate(10)
    with pytest.raises(CommandAuthError):
        stale.validate(9)
    assert PersistentReplayGuard(path).last_accepted == 10
    stale.validate(11)
    assert PersistentReplayGuard(path).last_accepted == 11


def test_competing_writer_fails_closed(tmp_path):
    path = tmp_path / "state.json"
    first, second = PersistentReplayGuard(path), PersistentReplayGuard(path)
    with first._locked():
        with pytest.raises(ReplayStateError, match="lock"):
            second.validate(1)
    assert first.last_accepted == second.last_accepted == -1
    second.validate(1)


def test_deleted_live_state_is_not_reinitialized(tmp_path):
    guard = PersistentReplayGuard(tmp_path / "state.json")
    guard.validate(2)
    os.unlink(guard.path)
    with pytest.raises(ReplayStateError):
        guard.validate(3)


def test_cli_requires_explicit_state_provisioning(tmp_path):
    source = tmp_path / "command.bin"
    key = b"k" * 32
    source.write_bytes(codec.pack_cmd_message({"name": "REBOOT"}, key=key, counter=1))
    args = ["unpack", str(source), "--key", key.hex(), "--replay-state",
            str(tmp_path / "state.json")]
    assert cli.main(args) == 1
    assert cli.main(args + ["--initialize-replay-state"]) == 0
    assert cli.main(args) == 1  # already consumed


def test_native_decode_budgets():
    import gistlink_native as native

    if not hasattr(native, "decompress_text"):
        pytest.skip("native extension not installed")
    zstd = pytest.importorskip("zstandard")
    bomb = zstd.ZstdCompressor().compress(b"x" * (MAX_OUTPUT_BYTES + 1))
    with pytest.raises(ValueError, match="limit"):
        native.decompress_text(bomb)
    with pytest.raises(ValueError, match="limit"):
        native.decompress_binary_float(b"", MAX_OUTPUT_BYTES + 4)
    with pytest.raises(ValueError, match="limit"):
        native.decompress_telemetry(b"", MAX_OUTPUT_BYTES + 4, 1)


@pytest.mark.parametrize("bps", [1200, 2400])
def test_real_codec2_voice_pipeline(bps):
    pytest.importorskip("pycodec2.pycodec2")
    from gistlink.voice import BITS_PER_FRAME

    frames = 100
    # Silence is sufficient to exercise real encoding/decoding without an audio asset.
    bits = frames * BITS_PER_FRAME
    vx = b"VX\2" + struct.pack("<II", frames, bits) + bytes((bits + 7) // 8)
    tid, entropy, body = compress._compress_voice(vx, bps)
    assert tid == compress.TRANSFORM_VOICE_C2
    pcm = compress._decompress_voice(body)
    assert len(pcm) == frames * 160 * 2
    assert entropy == 255
    with pytest.raises(ValueError, match="frame count"):
        compress._decompress_voice(body[:-1])
    wire = codec.pack_compressed_message(vx, "VOICE", voice_bps=bps)
    result = codec.unpack_compressed_stream(wire)
    assert result["complete"] and result["integrity_ok"]
    assert result["compression"]["transform_id"] == compress.TRANSFORM_VOICE_C2
    assert len(result["data"]) == len(pcm)


def test_independent_ccsds_packet_parser():
    independent = pytest.importorskip("spacepackets.ccsds")
    from gistlink import spacepacket

    atoms = codec.pack_text_message("Independent receiver loopback")
    packet = spacepacket.wrap(atoms, "TEXT", spacepacket.SpacePacketSequenceCounter())
    header = independent.SpacePacketHeader.unpack(packet[:6])
    assert header.apid == spacepacket.APID_MAP["TEXT"][0]
    assert header.data_len == len(atoms) - 1
    assert header.seq_count == 0
    assert bytes(header.pack()) == packet[:6]
    decoded = codec.unpack_stream(packet[6:6 + header.data_len + 1])
    assert decoded["message"]["text"] == "Independent receiver loopback"


def _hold_state_lock(path, ready, release):
    guard = PersistentReplayGuard(path)
    with guard._locked():
        ready.set()
        release.wait(15)


def test_replay_lock_excludes_another_process(tmp_path):
    import multiprocessing

    context = multiprocessing.get_context("spawn")
    ready, release = context.Event(), context.Event()
    path = tmp_path / "state.json"
    guard = PersistentReplayGuard(path)
    child = context.Process(target=_hold_state_lock, args=(path, ready, release))
    child.start()
    try:
        assert ready.wait(10)
        with pytest.raises(ReplayStateError, match="lock"):
            guard.validate(1)
    finally:
        release.set()
        child.join(10)
        if child.is_alive():
            child.terminate()
            child.join(5)
    assert child.exitcode == 0
    guard.validate(1)


def test_command_key_file_and_state_roundtrip(tmp_path):
    key = tmp_path / "key"
    key.write_bytes(b"k" * 32)
    key.chmod(0o600)
    command = tmp_path / "command.bin"
    state = tmp_path / "state.json"
    assert cli.main(["pack-cmd", '{"name":"REBOOT"}', str(command),
                     "--key-file", str(key), "--counter", "1"]) == 0
    assert cli.main(["unpack", str(command), "--key-file", str(key),
                     "--replay-state", str(state), "--initialize-replay-state"]) == 0
    assert cli.main(["unpack", str(command), "--key-file", str(key),
                     "--replay-state", str(state)]) == 1


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
def test_public_key_file_is_refused(tmp_path):
    from argparse import Namespace

    path = tmp_path / "key"
    path.write_bytes(b"k" * 32)
    path.chmod(0o644)
    with pytest.raises(ValueError, match="0600"):
        cli._command_key(Namespace(key_file=str(path), key=None))


def test_libfec_ccsds_loopback():
    import ctypes
    import ctypes.util

    pytest.importorskip("reedsolo")
    from gistlink import rs_fec

    path = os.environ.get("GISTLINK_LIBFEC") or ctypes.util.find_library("fec")
    if not path:
        pytest.skip("libfec not installed")
    fec = ctypes.CDLL(path)
    byte_pointer = ctypes.POINTER(ctypes.c_ubyte)
    fec.encode_rs_ccsds.argtypes = (byte_pointer, byte_pointer, ctypes.c_int)
    fec.encode_rs_ccsds.restype = None
    fec.decode_rs_ccsds.argtypes = (
        byte_pointer, ctypes.POINTER(ctypes.c_int), ctypes.c_int, ctypes.c_int
    )
    fec.decode_rs_ccsds.restype = ctypes.c_int
    data = bytes(range(223))
    source = (ctypes.c_ubyte * 223).from_buffer_copy(data)
    parity = (ctypes.c_ubyte * 32)()
    fec.encode_rs_ccsds(source, parity, 0)
    independent = data + bytes(parity)
    assert rs_fec.encode_codeblock(data, k=223, interleave=1) == independent
    noisy = bytearray(independent)
    for i in range(16):
        noisy[i * 13] ^= i + 1
    codeword = (ctypes.c_ubyte * 255).from_buffer_copy(noisy)
    assert fec.decode_rs_ccsds(codeword, None, 0, 0) == 16
    assert bytes(codeword) == independent
    recovered, corrected, ok = rs_fec.decode_codeblock(bytes(noisy), k=223, interleave=1)
    assert recovered == data and corrected == 16 and ok


def test_cli_and_framing_input_limits(tmp_path):
    from gistlink import tmframe

    path = tmp_path / "input"
    path.write_bytes(b"x" * 65)
    with pytest.raises(OSError, match="limit"):
        cli.read_bin(path, limit=64)
    with pytest.raises(DecodeLimitError):
        tmframe.decode_frames(b"x" * (MAX_INPUT_BYTES + 1))


def test_encoder_never_emits_an_over_budget_container(monkeypatch):
    monkeypatch.setattr(compress, "MAX_INPUT_BYTES", 32)
    with pytest.raises(DecodeLimitError):
        compress.compress(bytes(range(64)), "IMAGE")
