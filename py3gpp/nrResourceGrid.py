"""5G NR slot resource grid allocation."""

import numpy as np
from py3gpp.nrOFDMInfo import _symbols_per_slot


def nrResourceGrid(carrier, p=1):
    symbols_per_slot = _symbols_per_slot(carrier.SubcarrierSpacing, carrier.CyclicPrefix)
    if p == 1:
        grid = np.zeros((12 * carrier.NSizeGrid, symbols_per_slot), "complex")
    else:
        grid = np.zeros((12 * carrier.NSizeGrid, symbols_per_slot, p), "complex")
    return grid
