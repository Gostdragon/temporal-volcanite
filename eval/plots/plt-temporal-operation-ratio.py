import csv
import glob
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator
from matplotlib.patches import Patch
import numpy as np


SCRIPT_DIR = Path(__file__).resolve().parent
EVAL_DIR = SCRIPT_DIR.parent
PROJECT_DIR = EVAL_DIR.parent
PYTHON_DIR = PROJECT_DIR / "python"
VOLCANITE_SRC_DIR = PYTHON_DIR / "volcanite" / "src"

for import_path in (PYTHON_DIR, VOLCANITE_SRC_DIR):
    if import_path.exists():
        sys.path.insert(0, str(import_path))

from common import volcanite_colors, volcanite_colors_dark
from operations_const import MAX_THREADS, operations_string
from operations_csv_distribution import (
    collect_operation_rows,
    display_config_name,
    discover_operation_dirs,
    group_operation_files,
    normalize_config_name,
    operation_index_from_column,
    read_operations_csv,
    safe_path_name,
    write_operations_csv,
)


INPUT_OPERATION_GLOBS = [str(EVAL_DIR / "data" / "*" / "operations")]
OPERATION_DISTRIBUTION_ROOT = EVAL_DIR / "results" / "operation_distributions"
OUTPUT_ROOT = EVAL_DIR / "results" / "temporal_operation_ratios"
LEGEND_PATH = OUTPUT_ROOT / "temporal_operation_ratio_legend.png"
DISTRIBUTION_LEGEND_PATH = OUTPUT_ROOT / "temporal_operation_distribution_legend.png"

# In the exported operation distributions, lod_00 contains the finest grid.
FINEST_LOD_ID = 0
OVERWRITE = True
AXIS_LABEL_SIZE = 17
TICK_LABEL_SIZE = 13
DISTRIBUTION_TICK_LABEL_SIZE = 13
DISTRIBUTION_BUCKET_STEP = 0.5
DISTRIBUTION_BUCKET_COUNT = int(100.0 / DISTRIBUTION_BUCKET_STEP)
DISTRIBUTION_BUCKET_EDGES = np.linspace(0.0, 100.0, DISTRIBUTION_BUCKET_COUNT + 1)
DISTRIBUTION_BUCKET_CENTERS = DISTRIBUTION_BUCKET_EDGES[:-1] + DISTRIBUTION_BUCKET_STEP / 2
DISTRIBUTION_ZOOM_BY_DATASET = {
    # Set a dataset to True to zoom distribution plots to the occupied buckets.
    # Example: "spherical": True,
}


@dataclass
class RatioRow:
    frame_id: int
    finest_temporal: int
    finest_total: int
    coarser_temporal: int
    coarser_total: int

    @property
    def finest_ratio(self) -> float:
        return ratio_percent(self.finest_temporal, self.finest_total)

    @property
    def finest_non_temporal_ratio(self) -> float:
        return 100.0 - self.finest_ratio if self.finest_total else 0.0

    @property
    def coarser_ratio(self) -> float:
        return ratio_percent(self.coarser_temporal, self.coarser_total)

    @property
    def coarser_non_temporal_ratio(self) -> float:
        return 100.0 - self.coarser_ratio if self.coarser_total else 0.0


def ratio_percent(part: int, total: int) -> float:
    return part / total * 100.0 if total else 0.0


def total_temporal_ratio(rows: list[RatioRow], temporal_attr: str, total_attr: str) -> float:
    temporal = sum(getattr(row, temporal_attr) for row in rows)
    total = sum(getattr(row, total_attr) for row in rows)
    return ratio_percent(temporal, total)


def combined_temporal_ratio(rows: list[RatioRow]) -> float:
    temporal = sum(row.finest_temporal + row.coarser_temporal for row in rows)
    total = sum(row.finest_total + row.coarser_total for row in rows)
    return ratio_percent(temporal, total)


def is_temporal_operation(op_index: int) -> bool:
    if not 0 <= op_index < len(operations_string):
        return False
    return operations_string[op_index].upper().startswith("TEMPORAL_")


def operation_columns(rows: list[dict[str, str]]) -> tuple[list[str], set[str]]:
    all_columns: list[str] = []
    temporal_columns: set[str] = set()

    for column in rows[0].keys() if rows else []:
        op_index = operation_index_from_column(column)
        if op_index is None:
            continue
        all_columns.append(column)
        if is_temporal_operation(op_index):
            temporal_columns.add(column)

    return all_columns, temporal_columns


def int_value(row: dict[str, str], column: str) -> int:
    value = row.get(column, "")
    return int(value) if value not in ("", None) else 0


def load_dataset_rows(operation_dir: Path) -> list[dict[str, str]]:
    dataset_name = operation_dir.parent.name
    csv_path = OPERATION_DISTRIBUTION_ROOT / dataset_name / "operations.csv"

    if csv_path.exists():
        print(f"  [csv] using existing operation distribution -> {csv_path}")
        return read_operations_csv(csv_path)

    configs = group_operation_files(operation_dir)
    if not configs:
        return []

    print(f"  [csv] creating operation distribution -> {csv_path}")
    rows = collect_operation_rows(operation_dir, configs)
    write_operations_csv(rows, csv_path)
    return read_operations_csv(csv_path)


def aggregate_config_rows(rows: list[dict[str, str]]) -> tuple[list[RatioRow], list[int]]:
    all_columns, temporal_columns = operation_columns(rows)
    coarser_lod_ids = sorted({int(row["lod_id"]) for row in rows if int(row["lod_id"]) != FINEST_LOD_ID})
    by_frame: dict[int, dict[str, int]] = defaultdict(
        lambda: {
            "finest_temporal": 0,
            "finest_total": 0,
            "coarser_temporal": 0,
            "coarser_total": 0,
        }
    )

    for row in rows:
        frame_id = int(row["frame_id"])
        lod_id = int(row["lod_id"])
        total = sum(int_value(row, column) for column in all_columns)
        temporal = sum(int_value(row, column) for column in temporal_columns)
        bucket = by_frame[frame_id]

        if lod_id == FINEST_LOD_ID:
            bucket["finest_temporal"] += temporal
            bucket["finest_total"] += total
        else:
            bucket["coarser_temporal"] += temporal
            bucket["coarser_total"] += total

    return (
        [
            RatioRow(
                frame_id=frame_id,
                finest_temporal=values["finest_temporal"],
                finest_total=values["finest_total"],
                coarser_temporal=values["coarser_temporal"],
                coarser_total=values["coarser_total"],
            )
            for frame_id, values in sorted(by_frame.items())
        ],
        coarser_lod_ids,
    )


def format_lod_ids(lod_ids: list[int]) -> str:
    return ";".join(f"{lod_id:02d}" for lod_id in lod_ids)


def write_combined_ratio_csv(rows: list[RatioRow], csv_path: Path, total_ratio: float, coarser_lod_ids: list[int]) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "frame_id",
                "finest_lod_temporal_ops",
                "finest_lod_total_ops",
                "finest_lod_non_temporal_ops",
                "finest_lod_non_temporal_ratio_percent",
                "finest_lod_temporal_ratio_percent",
                "coarser_lod_ids",
                "coarser_lods_temporal_ops",
                "coarser_lods_total_ops",
                "coarser_lods_non_temporal_ops",
                "coarser_lods_non_temporal_ratio_percent",
                "coarser_lods_temporal_ratio_percent",
                "all_lods_total_temporal_ratio_percent",
            ],
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "frame_id": row.frame_id,
                    "finest_lod_temporal_ops": row.finest_temporal,
                    "finest_lod_total_ops": row.finest_total,
                    "finest_lod_non_temporal_ops": row.finest_total - row.finest_temporal,
                    "finest_lod_non_temporal_ratio_percent": f"{row.finest_non_temporal_ratio:.8f}",
                    "finest_lod_temporal_ratio_percent": f"{row.finest_ratio:.8f}",
                    "coarser_lod_ids": format_lod_ids(coarser_lod_ids),
                    "coarser_lods_temporal_ops": row.coarser_temporal,
                    "coarser_lods_total_ops": row.coarser_total,
                    "coarser_lods_non_temporal_ops": row.coarser_total - row.coarser_temporal,
                    "coarser_lods_non_temporal_ratio_percent": f"{row.coarser_non_temporal_ratio:.8f}",
                    "coarser_lods_temporal_ratio_percent": f"{row.coarser_ratio:.8f}",
                    "all_lods_total_temporal_ratio_percent": f"{total_ratio:.8f}",
                }
            )


def write_single_lod_ratio_csv(
    *,
    rows: list[RatioRow],
    csv_path: Path,
    lod_label: str,
    lod_id: int | str,
    temporal_values: list[int],
    total_values: list[int],
) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "frame_id",
                "lod_label",
                "lod_id",
                "temporal_ops",
                "non_temporal_ops",
                "total_ops",
                "temporal_ratio_percent",
                "non_temporal_ratio_percent",
            ],
        )
        writer.writeheader()
        for row, temporal, total in zip(rows, temporal_values, total_values):
            temporal_ratio = ratio_percent(temporal, total)
            writer.writerow(
                {
                    "frame_id": row.frame_id,
                    "lod_label": lod_label,
                    "lod_id": lod_id,
                    "temporal_ops": temporal,
                    "non_temporal_ops": total - temporal,
                    "total_ops": total,
                    "temporal_ratio_percent": f"{temporal_ratio:.8f}",
                    "non_temporal_ratio_percent": f"{(100.0 - temporal_ratio) if total else 0.0:.8f}",
                }
            )


def legend_handles() -> list:
    return [
        Patch(facecolor=volcanite_colors[6], edgecolor=volcanite_colors_dark[6], label="Temporal operations"),
        Patch(facecolor=volcanite_colors[0], edgecolor=volcanite_colors_dark[0], label="Non-temporal operations"),
        Patch(facecolor="white", edgecolor="#333333", hatch="//", label="Finest LOD"),
        Patch(facecolor="white", edgecolor="#333333", label="Coarser LODs"),
        Line2D([0], [0], color="#777777", linewidth=1.4, alpha=0.45, label="Temporal ratio reference"),
    ]


def save_standalone_legend(out_path: Path) -> None:
    if out_path.exists() and not OVERWRITE:
        print(f"[legend] skipped existing -> {out_path}")
        return

    fig, ax = plt.subplots(figsize=(9.5, 0.8))
    ax.axis("off")
    ax.legend(
        handles=legend_handles(),
        loc="center",
        ncol=len(legend_handles()),
        frameon=False,
        fontsize=10,
        handlelength=2.0,
        columnspacing=1.4,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"[legend] saved -> {out_path}")


def distribution_legend_handles() -> list:
    return [
        Patch(facecolor=volcanite_colors[6], edgecolor="#333333", hatch="//", label="Finest LOD distribution"),
        Patch(facecolor=volcanite_colors[6], edgecolor="#333333", label="Coarser LODs distribution"),
    ]


def save_distribution_legend(out_path: Path) -> None:
    if out_path.exists() and not OVERWRITE:
        print(f"[legend] skipped existing -> {out_path}")
        return

    fig, ax = plt.subplots(figsize=(5.6, 0.8))
    ax.axis("off")
    ax.legend(
        handles=distribution_legend_handles(),
        loc="center",
        ncol=len(distribution_legend_handles()),
        frameon=False,
        fontsize=10,
        handlelength=2.0,
        columnspacing=1.4,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"[legend] saved -> {out_path}")


def plot_ratio_rows(
    *,
    dataset_name: str,
    config_name: str,
    rows: list[RatioRow],
    out_path: Path,
    total_ratio: float,
    coarser_lod_ids: list[int],
) -> None:
    if out_path.exists() and not OVERWRITE:
        print(f"    [plot] skipped existing -> {out_path}")
        return

    frame_ids = [row.frame_id for row in rows]
    group_spacing = 1.55
    inner_gap = 0.12
    width = 0.36
    x = np.arange(len(frame_ids), dtype=float) * group_spacing
    finest_x = x - (width + inner_gap) / 2
    coarser_x = x + (width + inner_gap) / 2
    finest_temporal_values = [row.finest_ratio for row in rows]
    finest_non_temporal_values = [row.finest_non_temporal_ratio for row in rows]
    coarser_temporal_values = [row.coarser_ratio for row in rows]
    coarser_non_temporal_values = [row.coarser_non_temporal_ratio for row in rows]

    fig_width = max(10.0, min(32.0, len(frame_ids) * 0.5))
    fig, ax = plt.subplots(figsize=(fig_width, 6.2))
    ax.bar(
        finest_x,
        finest_temporal_values,
        width=width,
        color=volcanite_colors[6],
        edgecolor=volcanite_colors_dark[6],
        linewidth=0.8,
        hatch="//",
    )
    ax.bar(
        finest_x,
        finest_non_temporal_values,
        width=width,
        bottom=finest_temporal_values,
        color=volcanite_colors[0],
        edgecolor=volcanite_colors_dark[0],
        linewidth=0.8,
        hatch="//",
    )
    ax.bar(
        coarser_x,
        coarser_temporal_values,
        width=width,
        color=volcanite_colors[6],
        edgecolor=volcanite_colors_dark[6],
        linewidth=0.8,
    )
    ax.bar(
        coarser_x,
        coarser_non_temporal_values,
        width=width,
        bottom=coarser_temporal_values,
        color=volcanite_colors[0],
        edgecolor=volcanite_colors_dark[0],
        linewidth=0.8,
    )
    ax.axhline(
        total_ratio,
        color="#777777",
        linewidth=1.4,
        alpha=0.45,
    )

    label_stride = max(1, len(frame_ids) // 24)
    tick_positions = x[::label_stride]
    tick_labels = [str(frame_id) for frame_id in frame_ids[::label_stride]]
    ax.set_xticks(tick_positions)
    ax.set_xticklabels(tick_labels, rotation=45 if len(tick_labels) > 12 else 0, ha="right", fontsize=TICK_LABEL_SIZE)
    ax.tick_params(axis="y", labelsize=TICK_LABEL_SIZE)
    ax.set_xlabel("Time step", fontsize=AXIS_LABEL_SIZE)
    ax.set_ylabel("Operation distribution [%]", fontsize=AXIS_LABEL_SIZE)
    ax.set_title(
        "Finest and coarser LOD temporal vs. non-temporal operations - "
        f"{dataset_name} / {display_config_name(config_name)}"
    )
    ax.grid(axis="y", color="#dddddd", linewidth=0.7)
    ax.set_ylim(0, 100)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"    [plot] saved -> {out_path}")


def plot_single_lod_ratio_rows(
    *,
    dataset_name: str,
    config_name: str,
    rows: list[RatioRow],
    out_path: Path,
    lod_label: str,
    lod_id: int,
    temporal_ratios: list[float],
    non_temporal_ratios: list[float],
    reference_ratio: float,
    hatch: str | None = None,
) -> None:
    if out_path.exists() and not OVERWRITE:
        print(f"    [plot] skipped existing -> {out_path}")
        return

    frame_ids = [row.frame_id for row in rows]
    x = np.arange(len(frame_ids), dtype=float)
    width = 0.7

    fig_width = max(10.0, min(28.0, len(frame_ids) * 0.3))
    fig, ax = plt.subplots(figsize=(fig_width, 6.2))
    ax.bar(
        x,
        temporal_ratios,
        width=width,
        color=volcanite_colors[6],
        edgecolor=volcanite_colors_dark[6],
        linewidth=0.8,
        hatch=hatch,
    )
    ax.bar(
        x,
        non_temporal_ratios,
        width=width,
        bottom=temporal_ratios,
        color=volcanite_colors[0],
        edgecolor=volcanite_colors_dark[0],
        linewidth=0.8,
        hatch=hatch,
    )
    ax.axhline(
        reference_ratio,
        color="#777777",
        linewidth=1.4,
        alpha=0.45,
    )

    label_stride = max(1, len(frame_ids) // 24)
    tick_positions = x[::label_stride]
    tick_labels = [str(frame_id) for frame_id in frame_ids[::label_stride]]
    ax.set_xticks(tick_positions)
    ax.set_xticklabels(tick_labels, rotation=45 if len(tick_labels) > 12 else 0, ha="right", fontsize=TICK_LABEL_SIZE)
    ax.tick_params(axis="y", labelsize=TICK_LABEL_SIZE)
    ax.set_xlabel("Time step", fontsize=AXIS_LABEL_SIZE)
    ax.set_ylabel("Operation distribution [%]", fontsize=AXIS_LABEL_SIZE)
    lod_title = f"{lod_label} LOD {lod_id:02d}" if lod_id >= 0 else lod_label
    ax.set_title(
        f"{lod_title} temporal vs. non-temporal operations - "
        f"{dataset_name} / {display_config_name(config_name)}"
    )
    ax.grid(axis="y", color="#dddddd", linewidth=0.7)
    ax.set_ylim(0, 100)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"    [plot] saved -> {out_path}")


def rounded_distribution_counts(values: list[float]) -> np.ndarray:
    rounded = np.round(np.array(values, dtype=float) / DISTRIBUTION_BUCKET_STEP) * DISTRIBUTION_BUCKET_STEP
    rounded = np.clip(rounded, 0.0, 100.0)
    counts, _ = np.histogram(rounded, bins=DISTRIBUTION_BUCKET_EDGES)
    return counts.astype(int)


def plot_distribution(
    *,
    dataset_name: str,
    config_name: str,
    out_path: Path,
    lod_label: str,
    ratios: list[float],
    color,
    hatch: str | None = None,
    zoom_x: bool = False,
) -> None:
    if out_path.exists() and not OVERWRITE:
        print(f"    [distribution] skipped existing -> {out_path}")
        return

    counts = rounded_distribution_counts(ratios)
    fig, ax = plt.subplots(figsize=(11.5, 5.8))
    ax.bar(
        DISTRIBUTION_BUCKET_CENTERS,
        counts,
        width=DISTRIBUTION_BUCKET_STEP * 0.92,
        align="center",
        color=color,
        edgecolor="#333333",
        linewidth=0.4,
        hatch=hatch,
    )

    if zoom_x and np.any(counts):
        occupied = DISTRIBUTION_BUCKET_CENTERS[counts > 0]
        padding = max(DISTRIBUTION_BUCKET_STEP, 1.0)
        ax.set_xlim(max(0.0, occupied.min() - padding), min(100.0, occupied.max() + padding))
    else:
        ax.set_xlim(0.0, 100.0)

    ax.set_xlabel("Temporal operations [%]", fontsize=AXIS_LABEL_SIZE)
    ax.set_ylabel("Number of time steps", fontsize=AXIS_LABEL_SIZE)
    ax.set_title(
        f"{lod_label} temporal-operation distribution - "
        f"{dataset_name} / {display_config_name(config_name)}"
    )
    ax.grid(axis="y", color="#dddddd", linewidth=0.7)
    ax.set_axisbelow(True)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.set_ylim(bottom=0)
    ax.set_xticks(np.arange(0.0, 100.0 + 5.0, 5.0))
    ax.set_xticklabels(
        [f"{value:g}" for value in np.arange(0.0, 100.0 + 5.0, 5.0)],
        fontsize=DISTRIBUTION_TICK_LABEL_SIZE,
    )
    ax.tick_params(axis="y", labelsize=TICK_LABEL_SIZE)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"    [distribution] saved -> {out_path}")


def process_dataset(operation_dir: Path) -> None:
    dataset_name = operation_dir.parent.name
    rows = load_dataset_rows(operation_dir)
    if not rows:
        print(f"Skipping {dataset_name}: no operation rows found.", file=sys.stderr)
        return

    rows_by_config: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        rows_by_config[normalize_config_name(row["config"])].append(row)

    print(f"\nDataset {dataset_name}: {len(rows_by_config)} config(s)")
    for config_name, config_rows in sorted(rows_by_config.items()):
        ratio_rows, coarser_lod_ids = aggregate_config_rows(config_rows)
        if not ratio_rows:
            continue

        combined_rows = [
            row for row in ratio_rows
            if row.finest_temporal > 0 and row.coarser_temporal > 0
        ]
        finest_rows = [row for row in ratio_rows if row.finest_temporal > 0]
        coarser_rows = [row for row in ratio_rows if row.coarser_temporal > 0]
        if not finest_rows and not coarser_rows:
            print(
                f"  [config] {display_config_name(config_name)} skipped: "
                "no temporal operations in finest or coarser LODs"
            )
            continue

        finest_total_ratio = total_temporal_ratio(finest_rows, "finest_temporal", "finest_total")
        coarser_total_ratio = total_temporal_ratio(coarser_rows, "coarser_temporal", "coarser_total")
        zoom_distribution = DISTRIBUTION_ZOOM_BY_DATASET.get(dataset_name, False)

        config_out_dir = OUTPUT_ROOT / dataset_name / safe_path_name(config_name)
        csv_path = config_out_dir / "temporal_operation_ratio_over_time.csv"
        plot_path = config_out_dir / "temporal_operation_ratio_over_time.png"
        finest_csv_path = config_out_dir / "temporal_operation_ratio_over_time_finest.csv"
        finest_plot_path = config_out_dir / "temporal_operation_ratio_over_time_finest.png"
        finest_distribution_path = config_out_dir / "temporal_operation_distribution_finest.png"
        coarser_csv_path = config_out_dir / "temporal_operation_ratio_over_time_coarser_lods.csv"
        coarser_plot_path = config_out_dir / "temporal_operation_ratio_over_time_coarser_lods.png"
        coarser_distribution_path = config_out_dir / "temporal_operation_distribution_coarser_lods.png"

        print(f"  [config] {display_config_name(config_name)}")
        if combined_rows:
            total_ratio = combined_temporal_ratio(combined_rows)
            write_combined_ratio_csv(combined_rows, csv_path, total_ratio, coarser_lod_ids)
            print(f"    [csv] saved -> {csv_path}")
            plot_ratio_rows(
                dataset_name=dataset_name,
                config_name=config_name,
                rows=combined_rows,
                out_path=plot_path,
                total_ratio=total_ratio,
                coarser_lod_ids=coarser_lod_ids,
            )
        else:
            print("    [csv] skipped combined: no shared time steps with temporal operations")
            print("    [plot] skipped combined: no shared time steps with temporal operations")
        if finest_rows:
            write_single_lod_ratio_csv(
                rows=finest_rows,
                csv_path=finest_csv_path,
                lod_label="finest",
                lod_id=FINEST_LOD_ID,
                temporal_values=[row.finest_temporal for row in finest_rows],
                total_values=[row.finest_total for row in finest_rows],
            )
            print(f"    [csv] saved -> {finest_csv_path}")
            plot_single_lod_ratio_rows(
                dataset_name=dataset_name,
                config_name=config_name,
                rows=finest_rows,
                out_path=finest_plot_path,
                lod_label="Finest",
                lod_id=FINEST_LOD_ID,
                temporal_ratios=[row.finest_ratio for row in finest_rows],
                non_temporal_ratios=[row.finest_non_temporal_ratio for row in finest_rows],
                reference_ratio=finest_total_ratio,
                hatch="//",
            )
            plot_distribution(
                dataset_name=dataset_name,
                config_name=config_name,
                out_path=finest_distribution_path,
                lod_label="Finest LOD",
                ratios=[row.finest_ratio for row in finest_rows],
                color=volcanite_colors[6],
                hatch="//",
                zoom_x=zoom_distribution,
            )
        else:
            print(f"    [csv] skipped finest: no time steps with temporal operations")
            print(f"    [plot] skipped finest: no time steps with temporal operations")
            print(f"    [distribution] skipped finest: no time steps with temporal operations")
        if coarser_rows:
            write_single_lod_ratio_csv(
                rows=coarser_rows,
                csv_path=coarser_csv_path,
                lod_label="coarser_lods",
                lod_id=format_lod_ids(coarser_lod_ids),
                temporal_values=[row.coarser_temporal for row in coarser_rows],
                total_values=[row.coarser_total for row in coarser_rows],
            )
            print(f"    [csv] saved -> {coarser_csv_path}")
            plot_single_lod_ratio_rows(
                dataset_name=dataset_name,
                config_name=config_name,
                rows=coarser_rows,
                out_path=coarser_plot_path,
                lod_label="Coarser LODs",
                lod_id=-1,
                temporal_ratios=[row.coarser_ratio for row in coarser_rows],
                non_temporal_ratios=[row.coarser_non_temporal_ratio for row in coarser_rows],
                reference_ratio=coarser_total_ratio,
            )
            plot_distribution(
                dataset_name=dataset_name,
                config_name=config_name,
                out_path=coarser_distribution_path,
                lod_label="Coarser LODs",
                ratios=[row.coarser_ratio for row in coarser_rows],
                color=volcanite_colors[6],
                zoom_x=zoom_distribution,
            )
        else:
            print(f"    [csv] skipped coarser LODs: no time steps with temporal operations")
            print(f"    [plot] skipped coarser LODs: no time steps with temporal operations")
            print(f"    [distribution] skipped coarser LODs: no time steps with temporal operations")


def main() -> None:
    operation_dirs = discover_operation_dirs(INPUT_OPERATION_GLOBS)
    if not operation_dirs:
        # Useful when only cached operation-distribution CSVs are present.
        operation_dirs = [
            Path(match).parent / "operations"
            for match in glob.glob(str(OPERATION_DISTRIBUTION_ROOT / "*" / "operations.csv"))
        ]

    if not operation_dirs:
        print("No operation directories or cached operation CSV files found.", file=sys.stderr)
        sys.exit(1)

    print(
        f"Found {len(operation_dirs)} dataset(s). "
        f"CSV/HDF5 parsing may use up to {MAX_THREADS} worker(s) through shared helpers."
    )
    save_standalone_legend(LEGEND_PATH)
    save_distribution_legend(DISTRIBUTION_LEGEND_PATH)
    for operation_dir in sorted(operation_dirs):
        process_dataset(operation_dir)


if __name__ == "__main__":
    main()
