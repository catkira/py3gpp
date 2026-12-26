"""5G NR OFDM demodulation per 3GPP TS 38.211 sections 5.3.1 and 5.4."""

import numpy as np
from py3gpp.nrOFDMInfo import nrOFDMInfo


def nrOFDMDemodulate(
    carrier=None,
    waveform=None,
    nrb=None,
    scs=None,
    initialNSlot=None,
    CyclicPrefix=None,
    Nfft=None,
    SampleRate=None,
    CarrierFrequency=0,
    CyclicPrefixFraction=0.5,
):
    if waveform is None:
        raise ValueError("waveform must be provided.")
    waveform = np.asarray(waveform, dtype=complex)
    if waveform.ndim != 1:
        raise ValueError("waveform must be a 1D array.")
    if not 0.0 <= CyclicPrefixFraction <= 1.0:
        raise ValueError("CyclicPrefixFraction must be in the range [0, 1].")

    if carrier is None:
        if nrb is None:
            raise ValueError("nrb is needed without carrierConfig.")
        if scs is None:
            raise ValueError("scs is needed without carrierConfig.")
        if initialNSlot is None:
            raise ValueError("initialNSlot is needed without carrierConfig.")
    else:
        if nrb is None:
            nrb = carrier.NSizeGrid
        if initialNSlot is None:
            initialNSlot = carrier.NSlot

    if isinstance(initialNSlot, bool) or not isinstance(initialNSlot, (int, np.integer)) or initialNSlot < 0:
        raise ValueError("initialNSlot must be a non-negative integer.")
    initialNSlot = int(initialNSlot)

    ofdm_info = nrOFDMInfo(
        carrier=carrier,
        nrb=nrb,
        scs=scs,
        CyclicPrefix=CyclicPrefix,
        Nfft=Nfft,
        SampleRate=SampleRate,
    )
    nfft = ofdm_info["Nfft"]
    sample_rate = ofdm_info["SampleRate"]
    cp_lengths_subframe = ofdm_info["CyclicPrefixLengths"]
    symbol_lengths_subframe = ofdm_info["SymbolLengths"]
    symbols_per_slot = ofdm_info["SymbolsPerSlot"]
    slots_per_subframe = ofdm_info["SlotsPerSubframe"]
    symbols_per_subframe = len(cp_lengths_subframe)

    symbol_starts_subframe = np.zeros(symbols_per_subframe, dtype=int)
    if symbols_per_subframe > 1:
        symbol_starts_subframe[1:] = np.cumsum(symbol_lengths_subframe[:-1])

    start_sym_in_subframe = (initialNSlot % slots_per_subframe) * symbols_per_slot
    n_sc = int(nrb) * 12
    sc_start = (nfft - n_sc) // 2
    sc_end = sc_start + n_sc
    fft_bins = np.arange(nfft)

    idx = 0
    sym_idx = 0
    symbols = []

    while True:
        subframe_sym = (start_sym_in_subframe + sym_idx) % symbols_per_subframe
        cp_len = int(cp_lengths_subframe[subframe_sym])
        symbol_len = int(symbol_lengths_subframe[subframe_sym])
        if idx + symbol_len > waveform.shape[0]:
            break

        cp_advance = int(CyclicPrefixFraction * cp_len)
        symbol_t = waveform[idx + cp_advance : idx + cp_advance + nfft]
        symbol_f = np.fft.fftshift(np.fft.fft(symbol_t))

        cp_rem = cp_len - cp_advance
        if cp_rem != 0:
            symbol_f *= np.exp(1j * 2 * np.pi * cp_rem / nfft * fft_bins)
            symbol_f *= np.exp(1j * np.pi * cp_rem)

        symbol_f = symbol_f[sc_start:sc_end]

        # Phase compensation according to 3GPP TS 38.211 section 5.4
        if CarrierFrequency != 0:
            phase_sample_pos = int(symbol_starts_subframe[subframe_sym]) + cp_len
            symbol_f *= np.exp(1j * 2 * np.pi * CarrierFrequency / sample_rate * phase_sample_pos)

        symbols.append(symbol_f)
        idx += symbol_len
        sym_idx += 1

    if symbols:
        return np.column_stack(symbols)
    return np.zeros((n_sc, 0), dtype=complex)
