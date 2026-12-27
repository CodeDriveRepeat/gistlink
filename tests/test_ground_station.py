"""Software receiver qualification; install GNU Radio/gr-satellites to run."""
import time

import pytest

from gistlink import codec, tmframe


@pytest.mark.parametrize("errors_per_codeword", [0, 16, 17])
def test_gr_satellites_ccsds_receiver(errors_per_codeword):
    pytest.importorskip("gnuradio.gr")
    pytest.importorskip("satellites")
    pytest.importorskip("reedsolo")
    import pmt
    from gnuradio import blocks, gr
    from satellites.components.deframers import ccsds_rs_deframer
    from gistlink import rs_fec

    text = "GistLink receiver qualification over a one-way link. " * 40
    atoms = codec.pack_text_message(text, message_id=1234)
    transfer = tmframe.encode_frames(atoms, scid=42, randomise=False)
    frames = [transfer[i + 4:i + tmframe.WIRE_FRAME_SIZE]
              for i in range(0, len(transfer), tmframe.WIRE_FRAME_SIZE)]
    wire = bytearray()
    for frame in frames:
        # Channel coding order: TM frame -> RS -> randomizer -> attached sync.
        codeword = bytearray(tmframe.apply_prng(rs_fec.encode_codeblock(frame)))
        for lane in range(5):
            for error in range(errors_per_codeword):
                codeword[(error * 13 % 255) * 5 + lane] ^= error + 1
        wire += tmframe.ASM + codeword

    # Start off-boundary and pad the tail so the scheduler can flush the last PDU.
    symbols = ([-1.0] * 37
               + [1.0 if byte & (1 << bit) else -1.0
                  for byte in wire for bit in range(7, -1, -1)]
               + [-1.0] * 4096)
    graph = gr.top_block()
    source = blocks.vector_source_f(symbols, False)
    receiver = ccsds_rs_deframer(
        frame_size=tmframe.FRAME_SIZE, rs_interleaving=5,
        rs_basis="dual", scrambler="CCSDS", syncword_threshold=0,
    )
    messages = blocks.message_debug()
    graph.connect(source, receiver)
    graph.msg_connect((receiver, "out"), (messages, "store"))
    graph.start()
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if (errors_per_codeword <= 16 and messages.num_messages() >= len(frames)
                    and source.nitems_written(0) >= len(symbols)):
                break
            time.sleep(0.01)
        assert source.nitems_written(0) >= len(symbols)
    finally:
        graph.stop()
        graph.wait()

    if errors_per_codeword > 16:
        assert messages.num_messages() == 0
        return
    assert messages.num_messages() == len(frames)
    received = [bytes(pmt.u8vector_elements(pmt.cdr(messages.get_message(i))))
                for i in range(messages.num_messages())]
    assert received == frames
    recovered = codec.unpack_frames_tm(b"".join(tmframe.ASM + frame for frame in received),
                                       randomise=False)
    assert recovered["complete"] and recovered["integrity_ok"]
    assert recovered["message"]["text"] == text
