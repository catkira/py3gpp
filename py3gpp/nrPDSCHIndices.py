import numpy as np

from py3gpp.nrPDSCHDMRS import _pdsch_symbols
from py3gpp.nrPDSCHPTRSIndices import nrPDSCHPTRSIndices
from py3gpp.configs.nrPDSCHConfig import nrPDSCHConfig
from py3gpp.configs.nrCarrierConfig import nrCarrierConfig

def nrPDSCHIndices(carrier: nrCarrierConfig, pdsch: nrPDSCHConfig):
    allocated, dmrs = _pdsch_symbols(pdsch, carrier.SymbolsPerSlot)
    data_symbols = np.setdiff1d(allocated, dmrs)
    subcarriers = np.arange(pdsch.NRBSize * min(pdsch.PRBSet), pdsch.NRBSize * (max(pdsch.PRBSet) + 1))

    stride = carrier.NSizeGrid * pdsch.NRBSize
    bwp_start = carrier.NStartGrid if isinstance(pdsch.NStartBWP, list) else pdsch.NStartBWP
    bwp_offset = (bwp_start - carrier.NStartGrid) * pdsch.NRBSize
    indices = (data_symbols[:, None] * stride + bwp_offset + subcarriers).ravel()
    if not pdsch.EnablePTRS:
        return indices

    # PT-RS indices are BWP-relative. Map them to the carrier before excluding those REs.
    bwp_width = (pdsch.NSizeBWP or carrier.NSizeGrid) * pdsch.NRBSize
    symbols, offsets = np.divmod(nrPDSCHPTRSIndices(carrier, pdsch), bwp_width)
    ptrs = symbols * stride + bwp_offset + offsets
    return np.setdiff1d(indices, ptrs, assume_unique=True)


if __name__ == '__main__':
    pdsch = nrPDSCHConfig()
    carrier = nrCarrierConfig()
    carrier.NSizeGrid = 52
    pdsch.NSizeBWP = 25
    pdsch.NStartBWP = 10
    pdsch.PRBSet = np.arange(pdsch.NSizeBWP)
    indices = nrPDSCHIndices(carrier, pdsch)
    print(indices.shape)
    print(indices)
