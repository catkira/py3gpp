
# 38.211

from operator import index

import numpy as np

from py3gpp.nrPRBS import nrPRBS
from py3gpp.nrSymbolModulate import nrSymbolModulate
from py3gpp.configs.nrPDSCHConfig import nrPDSCHConfig
from py3gpp.configs.nrCarrierConfig import nrCarrierConfig

def nrPDSCHDMRS(cfg: nrPDSCHConfig, carrier: nrCarrierConfig):
    if cfg.DMRS.DMRSConfigurationType == 1:
        n_dmrs_per_re = 6
    else:
        n_dmrs_per_re = 4
    n_dmrs_bits_re = 2*n_dmrs_per_re

    dmrs_begin = n_dmrs_bits_re * min(cfg.PRBSet)
    dmrs_end = n_dmrs_bits_re * (max(cfg.PRBSet)+1)
    dmrs_size = n_dmrs_bits_re * (cfg.NSizeBWP or carrier.NSizeGrid)

    n_scid = 0
    nid = carrier.NCellID if isinstance(cfg.DMRS.NIDNSCID, list) else cfg.DMRS.NIDNSCID
    occupied_syms = PDSCHDMRSSyms(cfg, carrier.SymbolsPerSlot)

    # Start generation for every symbol
    dmrs_syms = np.array([], dtype=complex)
    for n_symb in occupied_syms:
        cinit_dmrs = PDSCHDMRScinit(carrier.SymbolsPerSlot, carrier.NSlot, n_symb, nid, n_scid)
        dmrs_prbs = nrPRBS(cinit_dmrs, dmrs_size)

        # Cut PRBS sequency
        dmrs_prbs = dmrs_prbs[dmrs_begin:dmrs_end]
        dmrs_syms = np.append(dmrs_syms, nrSymbolModulate(dmrs_prbs, "QPSK"))

    return dmrs_syms


# TS 38.211 Table 7.4.1.1.2-3. Additional single-symbol DM-RS positions
# for pos0, pos1, pos2 and pos3. Keys are the lower bounds of duration ranges.
_SINGLE_DMRS = {
    "A": {
        3: ((), (), (), ()),
        8: ((), (7,), (7,), (7,)),
        10: ((), (9,), (6, 9), (6, 9)),
        12: ((), (9,), (6, 9), (5, 8, 11)),
        13: ((), (11,), (7, 11), (5, 8, 11)),
    },
    "B": {
        2: ((), (), (), ()),
        5: ((), (4,), (4,), (4,)),
        8: ((), (6,), (3, 6), (3, 6)),
        9: ((), (7,), (4, 7), (4, 7)),
        11: ((), (8,), (4, 8), (3, 6, 9)),
        12: ((), (9,), (5, 9), (3, 6, 9)),
    },
}

# Table 7.4.1.1.2-4. First symbol of each additional pair.
_DOUBLE_DMRS = {
    "A": {4: ((), ()), 10: ((), (8,)), 13: ((), (10,))},
    "B": {5: ((), ()), 8: ((), (5,)), 10: ((), (7,)), 12: ((), (8,))},
}


def _symbol_index(value):
    """Accept integer-valued floats as well as Python and NumPy integers."""
    if isinstance(value, (float, np.floating)):
        if not value.is_integer():
            raise ValueError("Symbol parameters must be integers")
        return int(value)
    return index(value)


def _pdsch_symbols(cfg, symbols_per_slot):
    """Return allocated symbols and DM-RS symbols, both relative to the slot."""
    if len(cfg.SymbolAllocation) == 0:
        return np.array([], dtype=int), np.array([], dtype=int)
    start, length = map(_symbol_index, cfg.SymbolAllocation)
    stop = start + length
    if start < 0 or length < 0 or stop > symbols_per_slot:
        raise ValueError("SymbolAllocation must fit within the slot")
    if length == 0:
        return np.array([], dtype=int), np.array([], dtype=int)

    # TS 38.214 Table 5.1.2.1-1 and TS 38.211 section 7.4.1.1.2:
    # type A counts from the slot start, type B from the allocation start.
    mapping = cfg.MappingType
    if mapping == "A":
        origin, duration = 0, stop
        first = _symbol_index(cfg.DMRS.DMRSTypeAPosition)
        if length < 3 or start > first:
            raise ValueError("Type A needs at least three symbols and must include the first DM-RS")
    else:
        origin, duration = start, length
        first = start
        if not 2 <= length <= 13 or (symbols_per_slot == 12 and length not in (2, 4, 6)):
            raise ValueError("Invalid type B SymbolAllocation length")

    dmrs_len = _symbol_index(cfg.DMRS.DMRSLength)
    additional = _symbol_index(cfg.DMRS.DMRSAdditionalPosition)
    if dmrs_len not in (1, 2) or additional not in range(4 if dmrs_len == 1 else 2):
        raise ValueError("Invalid DMRSLength or DMRSAdditionalPosition")
    table = (_SINGLE_DMRS if dmrs_len == 1 else _DOUBLE_DMRS)[mapping]
    if duration < min(table) or first + dmrs_len > stop:
        raise ValueError("SymbolAllocation is too short for the requested DM-RS")

    row = table[max(d for d in table if d <= duration)]
    positions = [first] + [origin + offset for offset in row[additional]]
    dmrs = np.array([s + i for s in positions for i in range(dmrs_len)], dtype=int)
    return np.arange(start, stop), dmrs


def PDSCHDMRSSyms(cfg: nrPDSCHConfig, symbols_per_slot=14):
    return _pdsch_symbols(cfg, symbols_per_slot)[1]


def PDSCHDMRScinit(sps, n_slot, n_symb, NIDSCID, n_scid):
    return 2**17 * (sps * n_slot + n_symb + 1) * (2*NIDSCID + 1) + 2*NIDSCID + n_scid
