import numpy as np
import pytest

from py3gpp import (nrCarrierConfig, nrPDSCHConfig, nrPDSCHDMRS, nrPDSCHDMRSIndices,
                    nrPDSCHIndices, nrPDSCHPTRS, nrPDSCHPTRSIndices)


@pytest.mark.parametrize("mapping, allocation, additional, length, dmrs", [
    ("A", [0, 14], 0, 1, [2]),
    ("A", np.array([0., 14.]), 1.0, 1.0, [2, 11]),
    ("A", [1, 7], 1, 1, [2, 7]),
    ("A", [2, 12], 2, 1, [2, 7, 11]),
    ("A", [2, 11], 1, 2, [2, 3, 10, 11]),
    ("B", [6, 8], 0, 1, [6]),
    ("B", [6, 8], 1, 1, [6, 12]),
    ("B", [6, 8], 2, 1, [6, 9, 12]),
    ("B", [6, 8], 3, 1, [6, 9, 12]),
    ("B", [6, 8], 1, 2, [6, 7, 11, 12]),
    ("B", [12, 2], 0, 1, [12]),
    ("B", [1, 13], 3, 1, [1, 4, 7, 10]),
])
def test_data_and_dmrs_indices(mapping, allocation, additional, length, dmrs):
    carrier = nrCarrierConfig()
    cfg = nrPDSCHConfig()
    cfg.MappingType = mapping
    cfg.SymbolAllocation = allocation
    cfg.DMRS.DMRSAdditionalPosition = additional
    cfg.DMRS.DMRSLength = length
    cfg.PRBSet = [1]
    cfg.NStartBWP = 0
    stride = 12 * carrier.NSizeGrid
    start, count = map(int, allocation)
    data = [s for s in range(start, start + count) if s not in dmrs]

    # TS 38.211 Tables 7.4.1.1.2-3/4, absolute symbol numbers on the carrier grid.
    expected_dmrs = [s * stride + k for s in dmrs for k in range(12, 24, 2)]
    expected_data = [s * stride + k for s in data for k in range(12, 24)]
    np.testing.assert_array_equal(nrPDSCHDMRSIndices(carrier, cfg), expected_dmrs)
    np.testing.assert_array_equal(nrPDSCHIndices(carrier, cfg), expected_data)


def test_type_b_dmrs_uses_slot_symbol_for_sequence():
    carrier = nrCarrierConfig()
    cfg = nrPDSCHConfig()
    cfg.MappingType = "B"
    cfg.SymbolAllocation = np.array([6, 8])
    cfg.DMRS.DMRSAdditionalPosition = 1
    cfg.PRBSet = [0]
    # Gold sequences for slot 0, symbols 6 and 12, NID=1, NSCID=0.
    expected = np.array([1+1j, -1-1j, 1+1j, -1-1j, -1-1j, 1-1j,
                         1-1j, 1+1j, 1-1j, -1-1j, -1+1j, 1-1j]) / np.sqrt(2)
    np.testing.assert_allclose(nrPDSCHDMRS(cfg, carrier), expected)
    cfg.DMRS.NIDNSCID = 0
    cfg.EnablePTRS = 1
    np.testing.assert_allclose(nrPDSCHPTRS(carrier, cfg), np.full(6, (-1-1j) / np.sqrt(2)))


@pytest.mark.parametrize("mapping, allocation, length, expected", [
    ("A", [1, 6], 1, [1, 4, 6]),
    ("B", [0, 8], 1, [2, 4]),
    ("B", [1, 8], 2, [4]),
])
def test_ptrs_stays_in_allocation(mapping, allocation, length, expected):
    carrier = nrCarrierConfig()
    cfg = nrPDSCHConfig()
    cfg.MappingType = mapping
    cfg.SymbolAllocation = allocation
    cfg.PRBSet = [0, 1]
    cfg.DMRS.DMRSLength = length
    cfg.DMRS.DMRSAdditionalPosition = 1
    cfg.EnablePTRS = 1
    cfg.PTRS.TimeDensity = 2
    ptrs = nrPDSCHPTRSIndices(carrier, cfg)
    np.testing.assert_array_equal(ptrs, np.array(expected) * 12 * carrier.NSizeGrid + 12)
    assert nrPDSCHPTRS(carrier, cfg).size == len(expected)
    assert not np.intersect1d(nrPDSCHIndices(carrier, cfg), ptrs).size


def test_ptrs_with_offset_bwp():
    carrier = nrCarrierConfig(NStartGrid=5)
    cfg = nrPDSCHConfig()
    cfg.MappingType = "B"
    cfg.SymbolAllocation = [6, 8]
    cfg.NSizeBWP = 4
    cfg.NStartBWP = 8
    cfg.PRBSet = [1, 2]
    cfg.DMRS.DMRSAdditionalPosition = 1
    cfg.EnablePTRS = 1
    cfg.PTRS.TimeDensity = 2
    expected = [s * 12 * carrier.NSizeGrid + k for s in (7, 8, 9, 10, 11, 13)
                for k in range(48, 72) if not (s in (8, 10) and k == 60)]
    np.testing.assert_array_equal(nrPDSCHIndices(carrier, cfg), expected)


def test_extended_prefix_allocation():
    carrier = nrCarrierConfig(SubcarrierSpacing=60)
    carrier.CyclicPrefix = "extended"
    cfg = nrPDSCHConfig()
    cfg.MappingType = "B"
    cfg.SymbolAllocation = [6, 6]
    cfg.DMRS.DMRSAdditionalPosition = 1
    symbols = nrPDSCHDMRSIndices(carrier, cfg) // (12 * carrier.NSizeGrid)
    np.testing.assert_array_equal(np.unique(symbols), [6, 10])
    for allocation in ([7, 6], [6, 5]):
        cfg.SymbolAllocation = allocation
        with pytest.raises(ValueError):
            nrPDSCHDMRSIndices(carrier, cfg)


@pytest.mark.parametrize("allocation", [[], [6, 0]])
def test_empty_allocation(allocation):
    carrier = nrCarrierConfig()
    cfg = nrPDSCHConfig()
    cfg.SymbolAllocation = allocation
    cfg.EnablePTRS = 1
    assert nrPDSCHIndices(carrier, cfg).size == nrPDSCHDMRSIndices(carrier, cfg).size == 0
    assert nrPDSCHDMRS(cfg, carrier).size == 0
    assert nrPDSCHPTRSIndices(carrier, cfg).size == nrPDSCHPTRS(carrier, cfg).size == 0


@pytest.mark.parametrize("mapping, allocation, length", [
    ("A", [6, 8], 1), ("A", [1, 3.5], 1),
    ("B", [-1, 4], 1), ("B", [7, 8], 1), ("B", [0, 14], 1), ("B", [6, 4], 2),
])
def test_invalid_allocation(mapping, allocation, length):
    cfg = nrPDSCHConfig()
    cfg.MappingType = mapping
    cfg.SymbolAllocation = allocation
    cfg.DMRS.DMRSLength = length
    cfg.NStartBWP = 0
    with pytest.raises(ValueError):
        nrPDSCHIndices(nrCarrierConfig(), cfg)
