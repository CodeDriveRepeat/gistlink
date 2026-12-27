# Receiver qualification baseline

The default software baseline is **Ubuntu 24.04 LTS on x86-64, GNU Radio 3.10.9,
and gr-satellites 5.5.0**, using Ubuntu's packaged versions. It is an open-source
CCSDS receiver profile, not a claim about worldwide ground-station market share.
The [gr-satellites components guide](https://gr-satellites.readthedocs.io/en/latest/components.html)
documents its CCSDS synchronous randomizer and Reed-Solomon receiver blocks.

For later RF bench acceptance, the reference hardware is an **Ettus USRP B210
with UHD**. The vendor documents
[GNU Radio/UHD support](https://www.ettus.com/all-products/ub210-kit/).
No physical B210, antenna, demodulator or RF path is qualified by software CI.

## Software acceptance

`tests/test_ground_station.py` exercises the actual gr-satellites
`ccsds_rs_deframer`, rather than duplicating its decoding algorithm. GistLink
constructs TM frames, encodes dual-basis RS(255,223) codewords at interleave depth
five, applies the CCSDS randomizer to the whole codeblock, and attaches the sync
marker. The receiver consumes signed soft bit symbols after demodulation.

The cases cover:

- Clean reception with an off-boundary stream start and multiple TM frames.
- Correction of 16 erroneous symbols in each interleaved codeword.
- Rejection of the tested 17-error pattern beyond the correction capability.

Accepted receiver PDUs must match every transmitted TM frame exactly. GistLink
then validates the TM frame CRC, reassembles its atoms and checks end-to-end
integrity before comparing the recovered message to the source. This tests the
synchronization, randomizer, FEC and payload chain. It does not test RF carrier or
symbol timing recovery, real channel fading, throughput, or a hardware radio.

Run in a disposable Ubuntu 24.04 environment, from the repository checkout:

```sh
sudo apt-get update
sudo apt-get install -y --no-install-recommends \
    gnuradio gr-satellites python3-pytest python3-reedsolo
/usr/bin/python3 -m pytest tests/test_ground_station.py -v --tb=short
```

Use the system Python so it can find the distro GNU Radio bindings. The CI job
`GNU Radio / gr-satellites receiver` records installed package versions and
requires these dependencies before running the tests. The tests skip in ordinary
core-only environments; a skip is not qualification evidence.

## Verified result

The [receiver CI job](https://github.com/CodeDriveRepeat/gistlink/actions/runs/52125744694/job/161180752223)
passed all three cases on 2026-12-27, using the Ubuntu 24.04 packaged GNU Radio
3.10.9.2 and gr-satellites 5.5.0 stack. This was a hosted software loopback with
post-demodulation soft symbols; it did not access a physical SDR. The source
under test was commit `64e8673`.

## Operational acceptance still required

Validate the complete receiver/demodulator and real RF path with the reference
hardware or the deployment's actual radio. Use a conducted, properly attenuated
bench setup and the device manufacturer's operating limits. Establish the
mission's modulation, symbol rate, expected loss/burst behavior and acceptance
thresholds before making operational claims.

Validate restart/power-loss behavior on the actual replay-state storage and
apply the deployment's transport identity, command authorization and physical
interlocks. Software loopback does not replace those checks. See
[receiver deployment](DEPLOYMENT.md) for keys, state recovery and resource limits.

Based on work by [AstralCompression Creator](https://github.com/tomblanchard312/astralcompression).
