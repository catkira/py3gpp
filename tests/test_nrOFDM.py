"""Standalone unit tests for 5G NR OFDM info, modulation, demodulation, and CP numerology."""

import numpy as np
import pytest

from py3gpp.configs.nrCarrierConfig import nrCarrierConfig
from py3gpp.nrOFDMDemodulate import nrOFDMDemodulate
from py3gpp.nrOFDMInfo import nrOFDMInfo
from py3gpp.nrOFDMModulate import nrOFDMModulate
from py3gpp.nrResourceGrid import nrResourceGrid
from py3gpp.nrTimingEstimate import nrTimingEstimate


def _qpsk_grid(rng, n_sc, n_sym):
    re = rng.choice([-1.0, 1.0], size=(n_sc, n_sym))
    im = rng.choice([-1.0, 1.0], size=(n_sc, n_sym))
    return (re + 1j * im) / np.sqrt(2.0)


def _reference_ofdm_subframe_cp(mu, nfft, cyclic_prefix="normal"):
    """Independent 3GPP TS 38.211 section 5.3.1 CP length table for one 1 ms subframe."""
    slots_per_subframe = 2 ** mu
    if cyclic_prefix == "normal":
        n_sym = 14 * slots_per_subframe
        base_cp = 144 * nfft // 2048
        extra_cp = 16 * slots_per_subframe * nfft // 2048
        cp = np.full(n_sym, base_cp, dtype=int)
        cp[0] += extra_cp
        cp[7 * slots_per_subframe] += extra_cp
        return cp
    n_sym = 12 * slots_per_subframe
    ext_cp = 512 * nfft // 2048
    return np.full(n_sym, ext_cp, dtype=int)


def _reference_ofdm_modulate(
    grid, nfft, cp_lengths, sample_rate=None, carrier_freq=0.0, start_sym=0, subframe_sym_lens=None
):
    """Independent 3GPP TS 38.211 sections 5.3.1 and 5.4 baseband reference modulator."""
    n_sc, n_sym = grid.shape
    pad = (nfft - n_sc) // 2
    padded = np.pad(grid, ((pad, pad), (0, 0)))

    if carrier_freq != 0.0:
        assert sample_rate is not None and subframe_sym_lens is not None
        n_subframe = len(subframe_sym_lens)
        sym_starts = np.concatenate(([0], np.cumsum(subframe_sym_lens[:-1])))
        padded = padded.copy()
        for m in range(n_sym):
            sub_idx = (start_sym + m) % n_subframe
            sample_pos = sym_starts[sub_idx] + cp_lengths[m]
            padded[:, m] *= np.exp(-1j * 2 * np.pi * carrier_freq / sample_rate * sample_pos)

    time_syms = np.fft.ifft(np.fft.ifftshift(padded, axes=0), axis=0)
    parts = [np.concatenate((time_syms[-cp:, i], time_syms[:, i])) for i, cp in enumerate(cp_lengths)]
    return np.concatenate(parts)


@pytest.mark.parametrize(
    "mu,scs,nrb,fs,expected_nfft,expected_base_cp,expected_long_cp",
    [
        (0, 15, 52, 30720000, 2048, 144, 160),
        (1, 30, 51, 30720000, 1024, 72, 88),
        (2, 60, 24, 30720000, 512, 36, 52),
        (3, 120, 32, 61440000, 512, 36, 68),
        (4, 240, 32, 122880000, 512, 36, 100),
    ],
)
def test_normal_cp_subframe_length_positions_and_reference(
    mu, scs, nrb, fs, expected_nfft, expected_base_cp, expected_long_cp
):
    carrier = nrCarrierConfig(NSizeGrid=nrb, SubcarrierSpacing=scs, NSlot=0)
    info = nrOFDMInfo(carrier, SampleRate=fs)

    slots_per_subframe = 2 ** mu
    n_sym = 14 * slots_per_subframe
    expected_cp = _reference_ofdm_subframe_cp(mu, expected_nfft, "normal")

    assert info["Nfft"] == expected_nfft
    assert info["SampleRate"] == fs
    assert info["SymbolsPerSlot"] == 14
    assert info["SlotsPerSubframe"] == slots_per_subframe
    assert info["SlotsPerFrame"] == 10 * slots_per_subframe
    assert len(info["CyclicPrefixLengths"]) == n_sym
    assert np.array_equal(info["CyclicPrefixLengths"], expected_cp)
    assert np.array_equal(info["SymbolLengths"], expected_nfft + expected_cp)

    # Exact 1 ms subframe sample count independent of CP formula
    assert int(np.sum(info["SymbolLengths"])) == fs // 1000

    # Verify exact long CP count (always 2 per 1 ms subframe) and indices (0 and 7 * 2**mu)
    long_indices = np.flatnonzero(info["CyclicPrefixLengths"] == expected_long_cp)
    short_indices = np.flatnonzero(info["CyclicPrefixLengths"] == expected_base_cp)
    assert np.array_equal(long_indices, np.array([0, 7 * slots_per_subframe]))
    assert len(short_indices) == n_sym - 2

    # Analytical reference waveform check and TX/RX loopback
    rng = np.random.default_rng(100 + mu)
    grid = _qpsk_grid(rng, 12 * nrb, n_sym)
    waveform, mod_info = nrOFDMModulate(carrier, grid, SampleRate=fs)
    ref_waveform = _reference_ofdm_modulate(grid, expected_nfft, expected_cp)

    assert len(waveform) == fs // 1000
    assert mod_info["Nfft"] == expected_nfft
    assert mod_info["SampleRate"] == fs
    assert np.array_equal(mod_info["CyclicPrefixLengths"], expected_cp)
    assert np.array_equal(mod_info["SymbolLengths"], expected_nfft + expected_cp)
    assert np.allclose(waveform, ref_waveform, atol=1e-12, rtol=0.0)

    for cp_frac in (0.0, 0.5, 1.0):
        rx_from_ref = nrOFDMDemodulate(carrier, ref_waveform, SampleRate=fs, CyclicPrefixFraction=cp_frac)
        rx_from_tx = nrOFDMDemodulate(carrier, waveform, SampleRate=fs, CyclicPrefixFraction=cp_frac)
        assert rx_from_ref.shape == grid.shape
        assert np.allclose(rx_from_ref, grid, atol=1e-12, rtol=0.0)
        assert np.allclose(rx_from_tx, grid, atol=1e-12, rtol=0.0)


@pytest.mark.parametrize("scs,nrb", [(15, 52), (30, 51), (60, 24), (120, 32), (240, 32)])
def test_default_sample_rate_1ms_subframe(scs, nrb):
    carrier = nrCarrierConfig(NSizeGrid=nrb, SubcarrierSpacing=scs, NSlot=0)
    info = nrOFDMInfo(carrier)
    assert int(np.sum(info["SymbolLengths"])) == info["SampleRate"] // 1000
    assert info["SampleRate"] == info["Nfft"] * scs * 1000


@pytest.mark.parametrize("n_slot", [0, 1, 2, 3, 4, 7, 15, 39])
def test_nonzero_nslot_60khz_cp_alignment_and_carrier_nslot_sync(n_slot):
    carrier = nrCarrierConfig(NSizeGrid=24, SubcarrierSpacing=60, NSlot=n_slot)
    rng = np.random.default_rng(200 + n_slot)
    slot_grid = _qpsk_grid(rng, 24 * 12, 14)

    # Rely on carrier.NSlot (initialNSlot=None) for BOTH modulate and demodulate
    waveform, mod_info = nrOFDMModulate(carrier, slot_grid, SampleRate=30720000)

    # At 60 kHz (4 slots/subframe), slots 0 and 2 mod 4 start with long CP (52); slots 1 and 3 have all 36
    expected_cp = np.full(14, 36, dtype=int)
    if (n_slot % 4) in (0, 2):
        expected_cp[0] = 52
    assert np.array_equal(mod_info["CyclicPrefixLengths"], expected_cp)
    assert len(waveform) == int(np.sum(512 + expected_cp))

    rx_grid = nrOFDMDemodulate(carrier, waveform, SampleRate=30720000)
    assert rx_grid.shape == slot_grid.shape
    assert np.allclose(rx_grid, slot_grid, atol=1e-12, rtol=0.0)

    # Also test carrier-less interface with explicit initialNSlot
    rx_no_carrier = nrOFDMDemodulate(
        waveform=waveform,
        nrb=24,
        scs=60,
        initialNSlot=n_slot,
        SampleRate=30720000,
    )
    assert np.allclose(rx_no_carrier, slot_grid, atol=1e-12, rtol=0.0)


@pytest.mark.parametrize("carrier_freq", [0.0, 3.5e9, 28e9])
def test_multi_subframe_and_slot_concatenation_continuity(carrier_freq):
    # 2 full subframes (8 slots = 112 symbols) at 60 kHz
    scs = 60
    nrb = 24
    fs = 30720000
    n_slots = 8
    rng = np.random.default_rng(303)
    full_grid = _qpsk_grid(rng, 12 * nrb, 14 * n_slots)

    carrier_full = nrCarrierConfig(NSizeGrid=nrb, SubcarrierSpacing=scs, NSlot=0)
    full_wave, full_info = nrOFDMModulate(carrier_full, full_grid, SampleRate=fs, CarrierFrequency=carrier_freq)
    assert len(full_wave) == 2 * (fs // 1000)

    # Modulating slot-by-slot with NSlot = 0..7 must match continuous 2-subframe modulation sample-for-sample
    slot_waves = []
    for slot_idx in range(n_slots):
        slot_carrier = nrCarrierConfig(NSizeGrid=nrb, SubcarrierSpacing=scs, NSlot=slot_idx)
        slot_grid = full_grid[:, slot_idx * 14 : (slot_idx + 1) * 14]
        w_slot, _ = nrOFDMModulate(slot_carrier, slot_grid, SampleRate=fs, CarrierFrequency=carrier_freq)
        slot_waves.append(w_slot)
    concat_wave = np.concatenate(slot_waves)

    assert np.allclose(concat_wave, full_wave, atol=1e-12, rtol=0.0)

    # Compare against independent analytical reference (including TS 38.211 section 5.4 phase compensation)
    subframe_info = nrOFDMInfo(carrier_full, SampleRate=fs)
    ref_wave = _reference_ofdm_modulate(
        full_grid,
        subframe_info["Nfft"],
        full_info["CyclicPrefixLengths"],
        sample_rate=fs,
        carrier_freq=carrier_freq,
        start_sym=0,
        subframe_sym_lens=subframe_info["SymbolLengths"],
    )
    assert np.allclose(full_wave, ref_wave, atol=1e-12, rtol=0.0)

    # Full-waveform and per-slot demodulation
    rx_full = nrOFDMDemodulate(carrier_full, full_wave, SampleRate=fs, CarrierFrequency=carrier_freq)
    assert np.allclose(rx_full, full_grid, atol=1e-12, rtol=0.0)


@pytest.mark.parametrize("n_slot,n_sym", [(0, 1), (0, 5), (1, 9), (2, 7), (3, 11)])
def test_partial_slot_and_trailing_samples(n_slot, n_sym):
    carrier = nrCarrierConfig(NSizeGrid=24, SubcarrierSpacing=60, NSlot=n_slot)
    rng = np.random.default_rng(400 + n_slot * 20 + n_sym)
    grid = _qpsk_grid(rng, 24 * 12, n_sym)
    wave, info = nrOFDMModulate(carrier, grid, SampleRate=30720000)

    assert len(info["CyclicPrefixLengths"]) == n_sym
    assert len(wave) == int(np.sum(info["SymbolLengths"]))

    # Exact recovery
    rx = nrOFDMDemodulate(carrier, wave, SampleRate=30720000)
    assert rx.shape == grid.shape
    assert np.allclose(rx, grid, atol=1e-12, rtol=0.0)

    # Appending an incomplete trailing symbol (> Nfft samples, < Nfft + CP) must be ignored cleanly
    trailing = np.zeros(info["Nfft"] + 10, dtype=complex)
    rx_trailing = nrOFDMDemodulate(carrier, np.concatenate((wave, trailing)), SampleRate=30720000)
    assert rx_trailing.shape == grid.shape
    assert np.allclose(rx_trailing, grid, atol=1e-12, rtol=0.0)


def test_extended_cp_60khz_end_to_end():
    carrier = nrCarrierConfig(NSizeGrid=24, SubcarrierSpacing=60, NSlot=0)
    carrier.CyclicPrefix = "extended"

    slot_grid_template = nrResourceGrid(carrier)
    assert slot_grid_template.shape == (24 * 12, 12)

    info = nrOFDMInfo(carrier, SampleRate=30720000)
    assert info["Nfft"] == 512
    assert info["SymbolsPerSlot"] == 12
    assert info["SlotsPerSubframe"] == 4
    assert len(info["CyclicPrefixLengths"]) == 48
    assert np.all(info["CyclicPrefixLengths"] == 128)
    assert int(np.sum(info["SymbolLengths"])) == 30720

    rng = np.random.default_rng(505)
    subframe_grid = _qpsk_grid(rng, 24 * 12, 48)
    # carrier.CyclicPrefix must be picked up without passing CyclicPrefix="extended" explicitly
    waveform, mod_info = nrOFDMModulate(carrier, subframe_grid, SampleRate=30720000, CarrierFrequency=3.5e9)
    assert len(waveform) == 30720
    assert np.all(mod_info["CyclicPrefixLengths"] == 128)

    ref_wave = _reference_ofdm_modulate(
        subframe_grid,
        512,
        np.full(48, 128, dtype=int),
        sample_rate=30720000,
        carrier_freq=3.5e9,
        start_sym=0,
        subframe_sym_lens=info["SymbolLengths"],
    )
    assert np.allclose(waveform, ref_wave, atol=1e-12, rtol=0.0)

    rx_grid = nrOFDMDemodulate(carrier, waveform, SampleRate=30720000, CarrierFrequency=3.5e9)
    assert rx_grid.shape == subframe_grid.shape
    assert np.allclose(rx_grid, subframe_grid, atol=1e-12, rtol=0.0)

    # Verify nrTimingEstimate respects carrier.CyclicPrefix
    delay = 37
    padded = np.concatenate((np.zeros(delay, dtype=complex), waveform))
    est_delay = nrTimingEstimate(
        carrier=carrier,
        waveform=padded,
        refGrid=subframe_grid[:, :12],
        SampleRate=30720000,
        CarrierFrequency=3.5e9,
    )
    assert est_delay == delay


def test_non_default_nfft_and_sample_rate_combinations():
    # Nfft specified without SampleRate (previously crashed with TypeError)
    carrier = nrCarrierConfig(NSizeGrid=24, SubcarrierSpacing=60, NSlot=0)
    rng = np.random.default_rng(606)
    grid = _qpsk_grid(rng, 24 * 12, 56)

    wave_nfft, info_nfft = nrOFDMModulate(carrier, grid, Nfft=1024)
    assert info_nfft["Nfft"] == 1024
    assert info_nfft["SampleRate"] == 61440000
    assert len(wave_nfft) == 61440
    rx_nfft = nrOFDMDemodulate(carrier, wave_nfft, Nfft=1024)
    assert np.allclose(rx_nfft, grid, atol=1e-12, rtol=0.0)

    # Non-power-of-2 Nfft = 1536 (common 15 MHz LTE/NR FFT size, multiple of 128)
    carrier_1536 = nrCarrierConfig(NSizeGrid=79, SubcarrierSpacing=60, NSlot=0)
    info_1536 = nrOFDMInfo(carrier_1536, Nfft=1536)
    assert info_1536["SampleRate"] == 92160000
    assert int(np.sum(info_1536["SymbolLengths"])) == 92160
    assert info_1536["CyclicPrefixLengths"][0] == 156
    assert info_1536["CyclicPrefixLengths"][1] == 108
    assert info_1536["CyclicPrefixLengths"][28] == 156


def test_list_inputs_and_non_rb_multiple_grid_compat():
    # List input for grid and waveform
    carrier = nrCarrierConfig(NSizeGrid=4, SubcarrierSpacing=15, NSlot=0)
    grid_list = [[1.0 + 0.0j, -1.0 + 0.0j] for _ in range(48)]
    wave, info = nrOFDMModulate(carrier, grid_list)
    assert isinstance(wave, np.ndarray)
    assert isinstance(info["CyclicPrefixLengths"], np.ndarray)
    assert info["Nfft"] == 128
    rx = nrOFDMDemodulate(carrier, wave.tolist())
    assert isinstance(rx, np.ndarray)
    assert np.allclose(rx, np.asarray(grid_list, dtype=complex), atol=1e-12, rtol=0.0)

    # Grid without carrier where rows are not a multiple of 12 (matches examples/papr_comparison.ipynb)
    papr_grid = np.zeros((1024, 1), dtype=complex)
    papr_grid[512, 0] = 1.0
    papr_wave, papr_info = nrOFDMModulate(grid=papr_grid)
    assert papr_info["Nfft"] == 2048
    assert len(papr_wave) == 2048 + 160


@pytest.mark.parametrize(
    "options",
    [
        {"Nfft": 320},
        {"Nfft": 513},
        {"SampleRate": 19_200_000},
        {"SampleRate": 30_720_001},
        {"Nfft": 512, "SampleRate": 30_720_100},
        {"Nfft": 512, "SampleRate": 30_720_000.25},
        {"Nfft": 258, "CyclicPrefix": "extended"},
        {"Nfft": 128},
        {"SampleRate": 7_680_000},
    ],
)
def test_invalid_numerology_rejected_at_each_entry_point(options):
    carrier = nrCarrierConfig(NSizeGrid=20, SubcarrierSpacing=60)
    with pytest.raises(ValueError):
        nrOFDMInfo(carrier, **options)
    with pytest.raises(ValueError):
        nrOFDMModulate(carrier, np.ones((240, 1)), **options)
    with pytest.raises(ValueError):
        nrOFDMDemodulate(carrier, np.zeros(1024), **options)


def test_nfft_limits_and_no_silent_grid_trimming():
    with pytest.raises(ValueError, match="Nfft"):
        nrOFDMInfo(nrb=1, scs=60, Nfft=64, CyclicPrefix="extended")
    grid = np.zeros((624, 1), complex)
    grid[0] = 1
    with pytest.raises(ValueError, match="Nfft"):
        nrOFDMModulate(nrCarrierConfig(NSizeGrid=52), grid, Nfft=512)
    # The carrier fits, but the supplied grid itself does not.
    with pytest.raises(ValueError, match="Nfft"):
        nrOFDMModulate(nrCarrierConfig(NSizeGrid=20), grid, Nfft=512)


@pytest.mark.parametrize("scs", [15, 30, 120, 240])
def test_extended_cp_only_at_60_khz(scs):
    carrier = nrCarrierConfig(NSizeGrid=20, SubcarrierSpacing=scs)
    carrier.CyclicPrefix = "extended"
    with pytest.raises(ValueError, match="60"):
        nrOFDMInfo(carrier)
    with pytest.raises(ValueError, match="60"):
        nrResourceGrid(carrier)
    with pytest.raises(ValueError, match="60"):
        nrOFDMModulate(carrier, np.ones((240, 12)))
    with pytest.raises(ValueError, match="60"):
        nrOFDMDemodulate(carrier, np.zeros(1024))


@pytest.mark.parametrize("options", [{"scs": 45}, {"scs": 60, "CyclicPrefix": "bogus"}])
def test_carrierless_validation_does_not_depend_on_asserts(options):
    with pytest.raises(ValueError):
        nrOFDMModulate(grid=np.ones((240, 1)), **options)
    with pytest.raises(ValueError):
        nrOFDMDemodulate(waveform=np.zeros(1024), nrb=20, initialNSlot=0, **options)


@pytest.mark.parametrize("cp,nfft", [("normal", 384), ("extended", 320)])
def test_non_power_of_two_integer_cp_is_supported(cp, nfft):
    carrier = nrCarrierConfig(NSizeGrid=20, SubcarrierSpacing=60)
    carrier.CyclicPrefix = cp
    grid = _qpsk_grid(np.random.default_rng(18), 240, 4 * carrier.SymbolsPerSlot)
    fs = nfft * 60_000
    wave, info = nrOFDMModulate(carrier, grid, SampleRate=float(fs))
    assert info["Nfft"] == nfft
    assert len(wave) == fs // 1000
    np.testing.assert_allclose(nrOFDMDemodulate(carrier, wave, Nfft=nfft), grid, atol=1e-12)


def test_argument_validation():
    with pytest.raises(ValueError):
        nrOFDMInfo()
    with pytest.raises(ValueError):
        nrOFDMInfo(nrb=52, scs=45)
    with pytest.raises(ValueError):
        nrOFDMInfo(nrb=52, scs=15, CyclicPrefix="invalid")
    with pytest.raises(ValueError):
        nrOFDMInfo(nrb=24, scs=60, Nfft=512, SampleRate=61440000)
    with pytest.raises(ValueError):
        nrOFDMInfo(nrb=24, scs=60, SampleRate=float("inf"))
    with pytest.raises(ValueError):
        nrOFDMModulate(grid=None)
    with pytest.raises(ValueError):
        nrOFDMModulate(carrier=nrCarrierConfig(), grid=np.ones((52 * 12, 1)), initialNSlot=-1)
    with pytest.raises(ValueError):
        nrOFDMDemodulate(waveform=None)
    with pytest.raises(ValueError):
        nrOFDMDemodulate(carrier=nrCarrierConfig(), waveform=np.zeros(100), CyclicPrefixFraction=1.5)
    with pytest.raises(ValueError):
        nrOFDMDemodulate(carrier=nrCarrierConfig(NSizeGrid=52, SubcarrierSpacing=15), waveform=np.zeros(2000), Nfft=512)
