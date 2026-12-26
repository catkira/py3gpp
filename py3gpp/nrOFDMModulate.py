"""5G NR OFDM modulation per 3GPP TS 38.211 sections 5.3.1 and 5.4."""

import numpy as np
from py3gpp.nrOFDMInfo import nrOFDMInfo


# TODO: implement windowing
def nrOFDMModulate(
    carrier=None,
    grid=None,
    scs=None,
    initialNSlot=None,
    CyclicPrefix=None,
    Nfft=None,
    SampleRate=None,
    Windowing=None,
    CarrierFrequency=0,
):
    del Windowing
    if grid is None:
        raise ValueError("grid must be provided.")

    grid = np.asarray(grid, dtype=complex)
    if grid.ndim == 1:
        grid = grid[..., np.newaxis]
    elif grid.ndim != 2:
        raise ValueError("grid must be a 1D or 2D array.")

    if grid.shape[0] == 0:
        raise ValueError("grid must have at least one subcarrier.")
    if carrier is None:
        n_size_grid = max(1, grid.shape[0] // 12)
        if scs is None:
            scs = 15
        if initialNSlot is None:
            initialNSlot = 0
    else:
        n_size_grid = carrier.NSizeGrid
        if initialNSlot is None:
            initialNSlot = carrier.NSlot

    if isinstance(initialNSlot, bool) or not isinstance(initialNSlot, (int, np.integer)) or initialNSlot < 0:
        raise ValueError("initialNSlot must be a non-negative integer.")
    initialNSlot = int(initialNSlot)

    ofdm_info = nrOFDMInfo(
        carrier=carrier,
        nrb=n_size_grid,
        scs=scs,
        CyclicPrefix=CyclicPrefix,
        Nfft=Nfft,
        SampleRate=SampleRate,
    )
    nfft = ofdm_info["Nfft"]
    if grid.shape[0] > nfft:
        raise ValueError(f"Nfft ({nfft}) must cover all {grid.shape[0]} grid subcarriers.")
    sample_rate = ofdm_info["SampleRate"]
    cp_lengths_subframe = ofdm_info["CyclicPrefixLengths"]
    symbol_lengths_subframe = ofdm_info["SymbolLengths"]
    symbols_per_slot = ofdm_info["SymbolsPerSlot"]
    slots_per_subframe = ofdm_info["SlotsPerSubframe"]
    symbols_per_subframe = len(cp_lengths_subframe)

    symbol_starts_subframe = np.zeros(symbols_per_subframe, dtype=int)
    if symbols_per_subframe > 1:
        symbol_starts_subframe[1:] = np.cumsum(symbol_lengths_subframe[:-1])

    n_symbols = grid.shape[1]
    start_sym_in_subframe = (initialNSlot % slots_per_subframe) * symbols_per_slot
    sym_indices = (start_sym_in_subframe + np.arange(n_symbols)) % symbols_per_subframe
    cp_lengths = cp_lengths_subframe[sym_indices]
    symbol_lengths = symbol_lengths_subframe[sym_indices]

    info = {
        "Nfft": nfft,
        "SampleRate": sample_rate,
        "CyclicPrefixLengths": cp_lengths,
        "SymbolLengths": symbol_lengths,
    }

    waveform = np.empty(int(np.sum(symbol_lengths)), dtype=complex)
    n_fill = (nfft - grid.shape[0]) // 2
    out_idx = 0

    for sym_pos_in_grid in range(n_symbols):
        subframe_sym = int(sym_indices[sym_pos_in_grid])
        cp_len = int(cp_lengths[sym_pos_in_grid])
        symbol_len = int(symbol_lengths[sym_pos_in_grid])

        full_slot_grid = np.zeros(nfft, dtype=complex)
        full_slot_grid[n_fill : n_fill + grid.shape[0]] = grid[:, sym_pos_in_grid]

        # Phase compensation according to 3GPP TS 38.211 section 5.4
        if CarrierFrequency != 0:
            phase_sample_pos = int(symbol_starts_subframe[subframe_sym]) + cp_len
            full_slot_grid *= np.exp(-1j * 2 * np.pi * CarrierFrequency / sample_rate * phase_sample_pos)

        symbol_waveform = np.fft.ifft(np.fft.ifftshift(full_slot_grid))
        if cp_len > 0:
            waveform[out_idx : out_idx + cp_len] = symbol_waveform[-cp_len:]
        waveform[out_idx + cp_len : out_idx + symbol_len] = symbol_waveform
        out_idx += symbol_len

    return [waveform, info]
