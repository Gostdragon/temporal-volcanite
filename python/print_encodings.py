#  Copyright (C) 2024, Fabian Schiekel, Max Piochowiak, Karlsruhe Institute of Technology
#
#  This program is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program.  If not, see <https://www.gnu.org/licenses/>.

# DISCLAMER
# this file was created with the help of the Claude Sonnet 4.6 AI Model
# date March 2026
# https://claude.ai/share/b99de98b-964d-4133-9273-3a10d520fdfe

import sys
import os
import re
import matplotlib
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import matplotlib.patches as mpatches
matplotlib.use("Agg")
import numpy as np
import glob
import threading
from pathlib import Path

from operations_const import operations_string, make_cmap, _HEX_LUT, _BOOL_LUT
from volcanite.src.volcanite.converter import read_hdf5

# file to visualize the operation and time bit stream written by volcanite in case of compression error
# in order to work, the working directory needs to be the "~/volcanite" directory
# the visualizations are stored in the "~/volcanite/python/data/" directory

# toggle if only the finest LOD needs to be visualized
# all_lods = False
all_lods = True

SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
DATA_DIR = os.path.join(SCRIPT_DIR, "data")
RE_LOD = re.compile(rf".*operations_lod_(\d{{2}})$")


# ── File discovery ────────────────────────────────────────────────────────────

def find_file(pattern):
    matches = glob.glob(pattern, recursive=True)
    if not matches:
        raise FileNotFoundError(f"No file matching '{pattern}' found in {os.getcwd()}")
    if len(matches) > 1:
        print(f"Warning: multiple files match '{pattern}', using {matches[0]}")
    return matches[0]


# ── File loading — first line is "x y z" volume dimensions ───────────────────
def parse_file_operations(path):
    data = read_hdf5(path)
    data = data.ravel()

    return data

def parse_file_time_bit(path):
    """
    Parse a fixed-width, space-separated int file into time bits.

    Format:
      Line 0 : header (3 integers) – read dimensions
      Line 1 : space-separated bool tokens,
               Values fit in bool (max 1).

    No Python loop over tokens: all work is done in C via numpy.
      1. mmap the file  – pages loaded on demand, no eager RAM copy.
      2. Locate and read the header line on the raw byte view.
      3. Strip non-hex bytes with a boolean mask (drops spaces/newlines).
      4. Decode boolean
    """
    import mmap

    with open(path, "rb") as fh:
        mm = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        raw = np.frombuffer(mm, dtype=np.uint8)  # zero-copy view

        # Find end of header line and take a view of the data portion
        # extract volume dimensions
        first_newline = int(np.where(raw == ord('\n'))[0][0])
        header_line = raw[:first_newline].tobytes().decode('ascii').strip()
        x_dim, y_dim, z_dim = map(int, header_line.split())

        data = raw[first_newline + 1:]

        # Isolate time-step-digit bytes (drops spaces, \r, \n in one vectorized step)
        bits = _BOOL_LUT[data] != 255
        binary_bytes = data[bits].copy() - 48  # .copy() frees the mmap ref

        # Delete all views into the mmap before closing it
        del data, raw, bits

        mm.close()

    return (x_dim, y_dim, z_dim), binary_bytes


def print_encoding(lod: int, unique_ops: list[int], input_data_path: str, output_data_path: str):
    ops_file = find_file(os.path.join(input_data_path, "*operations_lod_0" + str(lod) + ".hdf5"))
    time_step_file = find_file(os.path.join(input_data_path, "*time_step_bits_lod_0" + str(lod) + ".bin"))

    print(f"  Loading operations from    : {ops_file}")
    operations = parse_file_operations(ops_file)

    print(f"  Loading time step bits from: {time_step_file}")
    (x, y, z), time_bits = parse_file_time_bit(time_step_file)

    assert operations.size == x * y * z, (
        f"Dimension mismatch: {ops_file} size {operations.size}, "
        f"{time_step_file} says {x}x{y}x{z}"
    )

    num_unique = len(unique_ops)
    op_colors, op_to_idx, op_to_color = make_cmap(unique_ops)

    listed_cmap = mcolors.ListedColormap(op_colors, name="distinct_ops")
    norm = mcolors.BoundaryNorm(range(num_unique + 1), num_unique)

    # ── Discrete colormap — one maximally distinct color per unique operation ──────
    # Pool of 60 hand-tuned perceptually distinct colors from tab20/tab20b/tab20c.
    # Colors are spread evenly across the pool so that numerically adjacent
    # operations (e.g. 3, 4, 5) are visually far apart instead of nearly identical.

    # ── Build per-slice index arrays ──────────────────────────────────────────────
    bits_array = np.array(time_bits, dtype=np.int32)

    # Map operation values to color indices vectorized
    op_idx_array = np.array([op_to_idx[op] for op in operations], dtype=np.int32)

    # Reshape directly into (Z, Y, X) — no loop needed
    op_volume = op_idx_array.reshape(z, y, x)
    bit_volume = bits_array.reshape(z, y, x)

    # Slices are just views into the volume — no copying
    op_slices = [op_volume[z] for z in range(z)]
    bit_slices = [bit_volume[z] for z in range(z)]

    # ── Helper: draw one slice onto an axes ──────────────────────────────────────

    def draw_slice(ax, op_grid, bit_grid, z):
        ax.imshow(op_grid, cmap=listed_cmap, norm=norm,
                  origin="lower", aspect="equal", interpolation="nearest")
        ax.set_xticks(np.arange(-0.5, x, 1), minor=True)
        ax.set_yticks(np.arange(-0.5, y, 1), minor=True)
        ax.grid(which="minor", color="#ffffff", linewidth=0.5, alpha=0.3)
        ax.tick_params(which="minor", length=0)
        ax.set_xticks(range(x))
        ax.set_yticks(range(y))
        ax.set_xticklabels(range(x), color="#aaaacc", fontsize=7)
        ax.set_yticklabels(range(y), color="#aaaacc", fontsize=7)
        ax.tick_params(colors="#aaaacc", labelsize=7)
        dot_size = min(8, max(3, 80 // max(x, y)))
        ys, xs = np.where(bit_grid == 1)
        if len(xs) > 0:
            ax.scatter(xs, ys, s=dot_size ** 2, color="white", edgecolors="#000000", linewidths=0.6, zorder=5)
        ax.set_title(f"z = {z}", color="#e0e0ff", fontsize=9, pad=4)
        ax.spines[:].set_color("#444466")

    # ── Save individual slices to data/slices/ ────────────────────────────────────

    SLICE_DIR = os.path.join(output_data_path, "slices", str(lod))
    os.makedirs(SLICE_DIR, exist_ok=True)
    print(f"  Saving individual slices to: {os.path.abspath(SLICE_DIR)}")

    for z in range(z):
        fig_s, ax_s = plt.subplots(figsize=(max(4, x), max(4, y)))
        fig_s.patch.set_facecolor("#1a1a2e")
        draw_slice(ax_s, op_slices[z], bit_slices[z], z)
        op_patches_s = [
            mpatches.Patch(color=op_to_color[op], label="op INVALID" if op == 0xFF else f"op {operations_string[op]}")
            for op in unique_ops]
        dot_handle_s = plt.Line2D([0], [0], marker="o", color="w",
                                  markerfacecolor="white", markeredgecolor="black",
                                  markersize=6, linestyle="None", label="entry from this time step")
        ax_s.legend(handles=op_patches_s + [dot_handle_s],
                    fontsize=7, facecolor="#2a2a4e", labelcolor="#e0e0ff",
                    edgecolor="#444466", framealpha=0.9, loc="upper right")
        slice_path = os.path.join(SLICE_DIR, f"slice_lod{lod}_z{z:02d}.png")
        fig_s.tight_layout(rect=(0., 0.00, 1., 0.97))
        fig_s.savefig(slice_path, dpi=150, bbox_inches="tight", facecolor=fig_s.get_facecolor())
        plt.close(fig_s)
        print(f"  Saved {slice_path}")

    print(f"  All {z} slices from lod {lod} saved.")

    # ── Shared legend handles ─────────────────────────────────────────────────────

    op_patches = [
        mpatches.Patch(color=op_to_color[op], label=f"op INVALID" if op == 0xFF else f"op {operations_string[op]}") for
        op in unique_ops]
    dot_handle = plt.Line2D([0], [0], marker="o", color="w",
                            markerfacecolor="white", markeredgecolor="black",
                            markersize=8, linestyle="None",
                            label="time_step_bit = 1")

    # ── Combined overview plot ────────────────────────────────────────────────────

    COLS = max(1, min(6, z))
    ROWS = int(np.ceil(z / COLS))

    fig_w = COLS * (x + 1.2)
    fig_h = ROWS * (y + 1.4) + 2
    fig, axes = plt.subplots(ROWS, COLS, figsize=(fig_w, fig_h), squeeze=False)
    fig.patch.set_facecolor("#1a1a2e")

    for z in range(z):
        row, col = divmod(z, COLS)
        draw_slice(axes[row][col], op_slices[z], bit_slices[z], z)

    for z in range(z, ROWS * COLS):
        row, col = divmod(z, COLS)
        axes[row][col].set_visible(False)

    fig.legend(handles=op_patches + [dot_handle],
               loc="lower center", ncol=min(8, num_unique + 1),
               fontsize=5, facecolor="#2a2a4e", labelcolor="#e0e0ff",
               edgecolor="#444466", framealpha=0.9)

    fig.suptitle("Operation grid slices", color="#e0e0ff",
                 fontsize=11, fontweight="bold")

    plt.tight_layout(rect=(0., 0.05, 1., 0.97))
    out_path = os.path.join(output_data_path, f"grid_visualization_{lod}.png")
    plt.savefig(out_path, dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
    print(f"  Saved grid_visualization_{lod}.png")


# ── Script starts here ────────────────────────────────────────────────────
def main():
    args = sys.argv[1:]

    input_data_paths = []
    output_data_paths = []
    for dir_name in args:
        if os.path.isabs(dir_name):
            input_data_paths.append(os.path.join(dir_name, "encodings"))
            output_data_paths.append(os.path.join(dir_name, "visualizations"))
        else:
            input_data_paths.append(os.path.join(DATA_DIR, dir_name, "encodings"))
            output_data_paths.append(os.path.join(DATA_DIR, dir_name, "visualizations"))

    datasets_lods: list[list[int]] = list(list())
    c = 0
    for dataset_path in input_data_paths:
        lods: list[int] = []
        # determine the LOD count
        if not all_lods:
            lods = [0]
        else:
            for p in Path(dataset_path).iterdir():
                if not p.is_file():
                    continue

                m = RE_LOD.match(p.stem)
                if m:
                    lods.append(int(m.group(1)))
        datasets_lods.append(lods)
        c += 1

    # ── First pass: collect all unique operations across all LODs and determine mapping to color values ─────────────────
    all_unique_ops = set()
    c = 0
    for lods in datasets_lods:
        print("\nProcess dataset " + str(Path(input_data_paths[c]).parent) + " -----------------------")
        for lod in lods:
            ops_file = find_file(os.path.join(input_data_paths[c], "*operations_lod_0" + str(lod) + ".hdf5"))
            operations = parse_file_operations(ops_file)
            all_unique_ops.update(operations)

        unique_ops = sorted(int(x) for x in all_unique_ops)
        num_unique = len(unique_ops)

        print(f"  Global unique operations ({num_unique}): {unique_ops}")

        threads = []
        for lod in lods:
            t = threading.Thread(target=print_encoding,
                                 args=(lod, unique_ops, input_data_paths[c], output_data_paths[c]))
            threads.append(t)
            t.start()

        for t in threads:
            t.join()


if __name__ == "__main__":
    main()
