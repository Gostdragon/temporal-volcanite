from __future__ import annotations

import argparse
import math
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.offsetbox import AnnotationBbox, OffsetImage

from operations_const import operations_string


SCRIPT_DIR = Path(__file__).resolve().parent
ICON_DIR = SCRIPT_DIR / "img"
DEFAULT_OUTPUT = SCRIPT_DIR.parent / "results" / "plots" / "operation_icon_legend.png"


def operation_icon_name(op_name: str) -> str | None:
    name = op_name.upper().strip()

    if name == "PARENT":
        return "op_parent.png"
    if name == "NEIGHBOR_X":
        return "op_neighbor_x.png"
    if name == "NEIGHBOR_Y":
        return "op_neighbor_y.png"
    if name == "NEIGHBOR_Z":
        return "op_neighbor_z.png"
    if name == "PALETTE_ADV":
        return "op_palette.png"
    if name == "PALETTE_LAST":
        return "op_palette_last.png"
    # if name == "PALETTE_D":
    #     return "op_palette_delta.png"
    if name == "TEMPORAL_LAST":
        return "op_temporal_last.png"
    if name == "TEMPORAL_NEIGHBOR_X":
        return "op_temporal_neighbor_x.png"
    if name == "TEMPORAL_NEIGHBOR_Y":
        return "op_temporal_neighbor_y.png"
    if name == "TEMPORAL_NEIGHBOR_Z":
        return "op_temporal_neighbor_z.png"
    if name == "STOP_BIT_BYTE":
        return "op_stop.png"
    if name == "TEMPORAL_STOP_BIT_BYTE":
        return "op_temporal_stop.png"

    match = re.match(r"TEMPORAL_DELTA_([XYZ])\s+D([2-5])$", name)
    if match:
        axis = match.group(1).lower()
        distance = match.group(2)
        return f"op_temporal_delta_{axis}_d{distance}.png"

    return None


def operation_entries(icon_dir: Path) -> list[tuple[int, str, Path]]:
    entries: list[tuple[int, str, Path]] = []

    for op_index, op_name in enumerate(operations_string):
        if not op_name:
            continue

        icon_name = operation_icon_name(op_name)
        if not icon_name:
            continue

        icon_path = icon_dir / icon_name
        if icon_path.exists():
            entries.append((op_index, op_name, icon_path))
        else:
            print(f"[warn] missing icon for {op_name}: {icon_path}")

    stop_bit_indices = {
        op_index
        for op_index, op_name, _ in entries
        if op_name in {"TEMPORAL_STOP_BIT_BYTE", "STOP_BIT_BYTE"}
    }
    return sorted(
        entries,
        key=lambda entry: (
            128 if entry[1] == "STOP_BIT_BYTE" else
            64 if entry[1] == "TEMPORAL_STOP_BIT_BYTE" else
            entry[0],
            entry[0] in stop_bit_indices,
        ),
    )


def draw_legend(entries: list[tuple[int, str, Path]], output: Path, columns: int) -> None:
    if not entries:
        raise ValueError("No operation icons found.")

    rows = math.ceil(len(entries) / columns)
    cell_width = 4.4
    cell_height = 1.0
    fig, ax = plt.subplots(figsize=(columns * cell_width, rows * cell_height))

    ax.set_xlim(0, columns)
    ax.set_ylim(0, rows)
    ax.axis("off")

    for entry_index, (op_index, op_name, icon_path) in enumerate(entries):
        row = rows - 1 - entry_index // columns
        col = entry_index % columns

        image = plt.imread(icon_path)
        image_box = OffsetImage(image, zoom=0.22)
        icon = AnnotationBbox(
            image_box,
            (col + 0.18, row + 0.5),
            frameon=False,
            box_alignment=(0.5, 0.5),
            pad=0,
        )
        ax.add_artist(icon)

        ax.text(
            col + 0.38,
            row + 0.5,
            op_name,
            ha="left",
            va="center",
            fontsize=10,
            fontweight="bold",
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=200, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)
    print(f"saved -> {output}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a legend mapping operation icons to operation names."
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Output image path. Defaults to {DEFAULT_OUTPUT}",
    )
    parser.add_argument(
        "--icon-dir",
        type=Path,
        default=ICON_DIR,
        help=f"Directory containing operation icon PNGs. Defaults to {ICON_DIR}",
    )
    parser.add_argument(
        "--columns",
        type=int,
        default=3,
        help="Number of legend columns.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    entries = operation_entries(args.icon_dir)
    draw_legend(entries, args.output, max(1, args.columns))


if __name__ == "__main__":
    main()
