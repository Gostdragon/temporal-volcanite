# values of operations from constants.incl---------------------------
# for mapping the written hex values in case of compression error to the operations strings

# in case of temporal byte compression, 8 bit are used for storing operations
# 4th/(7th & 8th) bit is always used as STOP BIT
# STOP_BIT = 8               # 0000 1000 4th bit, stops the hierarchical traversal into finer nodes as they are all constant
STOP_BIT_BYTE = 128         # 1000 0000 8th bit, stops the hierarchical traversal into finer nodes as they are all constant
TEMPORAL_STOP_BIT_BYTE = 64 # 0100 0000 7th bit, stops the hierarchical traversal into finer nodes as they are all constant
# SXXX/#XXXXSXXX least significant 3 bits / all but the 4th bit store operation:
PARENT = 0               # copy label from parent node
# the following must be true: neighbor_z = neighbor_y+1 = neighbor_x+2
NEIGHBOR_X = 1           # copy label from x-axis neighbor with different parent node or its parent if not decoded
NEIGHBOR_Y = 2           # copy label from x-axis neighbor with different parent node or its parent if not decoded
NEIGHBOR_Z = 3           # copy label from x-axis neighbor with different parent node or its parent if not decoded
PALETTE_ADV = 4          # read palette label at the palette top pointer and advance the top pointer by 1
PALETTE_LAST = 5         # re-read palette last palette label, located 1 entry before the top pointer, again
PALETTE_D = 6            # re-read palette label from D+2 entries before the top pointer. D follows in encoding stream.
TEMPORAL_LAST = 7        # re-read label from brick from previous time step. Currently only for the finest LOD
TEMPORAL_NEIGHBOR_X = 8  # re-read label from brick from previous time step. Currently only for the finest LOD
TEMPORAL_NEIGHBOR_Y = 9  # re-read label from brick from previous time step. Currently only for the finest LOD
TEMPORAL_NEIGHBOR_Z = 10 # re-read label from brick from previous time step. Currently only for the finest LOD
TEMPORAL_DELTA_X = 11
TEMPORAL_DELTA_Y = 12
TEMPORAL_DELTA_Z = 13
# NEXT_OP = 16
INVALID = 0xFF

RANS_ALPHABET_SIZE_BYTE = 256

operations_string = []
for i in range(RANS_ALPHABET_SIZE_BYTE):
    operations_string.append("")

operations_string[STOP_BIT_BYTE] = "STOP_BIT_BYTE"
operations_string[TEMPORAL_STOP_BIT_BYTE] = "TEMPORAL_STOP_BIT_BYTE"
operations_string[PARENT] = "PARENT"
operations_string[NEIGHBOR_X] = "NEIGHBOR_X"
operations_string[NEIGHBOR_Y] = "NEIGHBOR_Y"
operations_string[NEIGHBOR_Z] = "NEIGHBOR_Z"
operations_string[PALETTE_ADV] = "PALETTE_ADV"
operations_string[PALETTE_LAST] = "PALETTE_LAST"
operations_string[PALETTE_D] = "PALETTE_D"
operations_string[TEMPORAL_LAST] = "TEMPORAL_LAST"
operations_string[TEMPORAL_NEIGHBOR_X] = "TEMPORAL_NEIGHBOR_X"
operations_string[TEMPORAL_NEIGHBOR_Y] = "TEMPORAL_NEIGHBOR_Y"
operations_string[TEMPORAL_NEIGHBOR_Z] = "TEMPORAL_NEIGHBOR_Z"
operations_string[TEMPORAL_DELTA_X] = "TEMPORAL_DELTA_X D2"
operations_string[TEMPORAL_DELTA_X + 16] = "TEMPORAL_DELTA_X D3"
operations_string[TEMPORAL_DELTA_X + 32] = "TEMPORAL_DELTA_X D4"
operations_string[TEMPORAL_DELTA_X + 48] = "TEMPORAL_DELTA_X D5"
operations_string[TEMPORAL_DELTA_Y] = "TEMPORAL_DELTA_Y D2"
operations_string[TEMPORAL_DELTA_Y + 16] = "TEMPORAL_DELTA_Y D3"
operations_string[TEMPORAL_DELTA_Y + 32] = "TEMPORAL_DELTA_Y D4"
operations_string[TEMPORAL_DELTA_Y + 48] = "TEMPORAL_DELTA_Y D5"
operations_string[TEMPORAL_DELTA_Z] = "TEMPORAL_DELTA_Z D2"
operations_string[TEMPORAL_DELTA_Z + 16] = "TEMPORAL_DELTA_Z D3"
operations_string[TEMPORAL_DELTA_Z + 32] = "TEMPORAL_DELTA_Z D4"
operations_string[TEMPORAL_DELTA_Z + 48] = "TEMPORAL_DELTA_Z D5"

# helper functions --------------------------------------------------
import matplotlib as plt
import numpy as np

COLOR_SEED = 4  # change this to shift the color assignment


def make_cmap(unique_ops: list):
    color_pool = (list(plt.cm.tab20.colors) + list(plt.cm.tab20b.colors) + list(plt.cm.tab20c.colors))

    rng = np.random.default_rng(COLOR_SEED)
    rng.shuffle(color_pool)

    # determine some colors for special operation values, which should be at the end of the color scale
    op_colors = [color_pool[59] if i == 0xFFF else color_pool[58] if i == STOP_BIT_BYTE else color_pool[
        57] if i == TEMPORAL_STOP_BIT_BYTE else color_pool[i % 60] for i in unique_ops]

    op_to_idx = {op: i for i, op in enumerate(unique_ops)}
    op_to_color = {op: op_colors[i] for i, op in enumerate(unique_ops)}

    return op_colors, op_to_idx, op_to_color


# Lookup table: ASCII byte → nibble (0–15); 255 = not a hex digit.
# Built once at import time; shared read-only across all threads.
_HEX_LUT = np.full(256, 255, dtype=np.uint8)
_HEX_LUT[ord('0'):ord('9') + 1] = np.arange(10, dtype=np.uint8)
_HEX_LUT[ord('a'):ord('f') + 1] = np.arange(10, 16, dtype=np.uint8)
_HEX_LUT[ord('A'):ord('F') + 1] = np.arange(10, 16, dtype=np.uint8)

_BOOL_LUT = np.full(256, 255, dtype=np.uint8)
_BOOL_LUT[ord('0')] = 0
_BOOL_LUT[ord('1')] = 1

# other constants ---------------------------------------------------
MAX_THREADS = 16
