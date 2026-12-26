"""5G NR OFDM modulation parameters per 3GPP TS 38.211 sections 4.2, 4.3, and 5.3.1."""

import numpy as np

_SCS_TO_MU = {15: 0, 30: 1, 60: 2, 120: 3, 240: 4}
_MIN_NFFT = 128


def _resolve_nfft_and_sample_rate(nrb, scs, nfft, sample_rate):
    """Resolve only rates that can be generated without resampling."""
    spacing_hz = int(scs) * 1000
    if sample_rate is not None:
        if (
            isinstance(sample_rate, bool)
            or not isinstance(sample_rate, (int, float, np.integer, np.floating))
            or not np.isfinite(sample_rate)
            or sample_rate <= 0
            or sample_rate != int(sample_rate)
        ):
            raise ValueError("SampleRate must be a finite positive integer number of Hz.")
        sample_rate = int(sample_rate)

    if nfft is None:
        if sample_rate is None:
            nfft = _MIN_NFFT
            while nfft * 0.85 < nrb * 12:
                nfft *= 2
        else:
            nfft, remainder = divmod(sample_rate, spacing_hz)
            if remainder:
                raise ValueError("SampleRate must be a positive integer multiple of scs * 1000.")
    elif isinstance(nfft, bool) or not isinstance(nfft, (int, np.integer)):
        raise ValueError("Nfft must be an integer.")

    nfft = int(nfft)
    if nfft < max(_MIN_NFFT, nrb * 12):
        raise ValueError(f"Nfft ({nfft}) must be at least {_MIN_NFFT} and cover all {nrb * 12} subcarriers.")
    if sample_rate is not None and sample_rate != nfft * spacing_hz:
        raise ValueError("SampleRate must equal Nfft * scs * 1000.")
    return nfft, nfft * spacing_hz


def _symbols_per_slot(scs, cyclic_prefix):
    """Validate the SCS/CP combination before allocating a grid or waveform."""
    if scs not in _SCS_TO_MU:
        raise ValueError(f"SubcarrierSpacing must be one of {list(_SCS_TO_MU)}, got {scs}.")
    if cyclic_prefix not in ("normal", "extended"):
        raise ValueError("CyclicPrefix must be 'normal' or 'extended'.")
    if cyclic_prefix == "extended" and scs != 60:
        raise ValueError("Extended cyclic prefix requires 60 kHz subcarrier spacing.")
    return 14 if cyclic_prefix == "normal" else 12


def nrOFDMInfo(carrier=None, nrb=None, scs=None, CyclicPrefix=None, Nfft=None, SampleRate=None):
    """Return one subframe of integer-sample OFDM timing, without resampling."""
    if carrier is not None:
        if nrb is None:
            nrb = carrier.NSizeGrid
        if scs is None:
            scs = carrier.SubcarrierSpacing
        if CyclicPrefix is None:
            CyclicPrefix = carrier.CyclicPrefix
    else:
        if nrb is None or scs is None:
            raise ValueError("carrier is needed when no nrb or scs is given.")
        if CyclicPrefix is None:
            CyclicPrefix = "normal"

    if isinstance(nrb, bool) or not isinstance(nrb, (int, np.integer)) or nrb <= 0:
        raise ValueError("nrb must be a positive integer.")
    symbols_per_slot = _symbols_per_slot(scs, CyclicPrefix)

    mu = _SCS_TO_MU[scs]
    nfft, sample_rate = _resolve_nfft_and_sample_rate(int(nrb), scs, Nfft, SampleRate)

    slots_per_subframe = 2 ** mu
    slots_per_frame = 10 * slots_per_subframe
    symbols_per_subframe = symbols_per_slot * slots_per_subframe

    # TS 38.211 section 5.3.1: at the native sample rate the normal CP is
    # 144/2048 = 9/128 of Nfft. Rounding each CP independently causes drift.
    if CyclicPrefix == "normal":
        if nfft % 128:
            raise ValueError("Nfft must be a multiple of 128 for integer normal CP lengths.")
        base_cp = 9 * (nfft // 128)
        long_cp = base_cp + slots_per_subframe * (nfft // 128)
        cp_lengths = np.full(symbols_per_subframe, base_cp, dtype=int)
        # 3GPP TS 38.211 section 5.3.1: long CP at l = 0 and l = 7 * 2**mu in each 1 ms subframe
        cp_lengths[0] = long_cp
        cp_lengths[7 * slots_per_subframe] = long_cp
    else:
        if nfft % 4:
            raise ValueError("Nfft must be a multiple of 4 for integer extended CP lengths.")
        cp_lengths = np.full(symbols_per_subframe, nfft // 4, dtype=int)

    symbol_lengths = nfft + cp_lengths

    return {
        "Nfft": nfft,
        "SampleRate": sample_rate,
        "CyclicPrefixLengths": cp_lengths,
        "SymbolLengths": symbol_lengths,
        "SymbolsPerSlot": symbols_per_slot,
        "SlotsPerSubframe": slots_per_subframe,
        "SlotsPerFrame": slots_per_frame,
    }
