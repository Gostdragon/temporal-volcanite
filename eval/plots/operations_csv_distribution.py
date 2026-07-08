import csv
import glob
import re
import sys
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.offsetbox import AnnotationBbox, OffsetImage
import numpy as np


SCRIPT_DIR = Path(__file__).resolve().parent
EVAL_DIR = SCRIPT_DIR.parent
PROJECT_DIR = EVAL_DIR.parent
PYTHON_DIR = PROJECT_DIR / "python"
VOLCANITE_SRC_DIR = PYTHON_DIR / "volcanite" / "src"

# Edit these values to choose inputs, outputs, and whether the script should
# materialize operation rows as CSV before plotting.
INPUT_OPERATION_GLOBS = [str(PROJECT_DIR / "eval" / "data" / "*" / "operations")]
OUTPUT_ROOT: Path | None = PROJECT_DIR / "eval" / "results" / "operation_distributions"
CONVERT_TO_CSV = True
STORE_ONLY_EVERY_NTH_FRAME_PLOT = True
FRAME_PLOT_STRIDE = 4
USE_OPERATION_ICONS = True
OPERATION_ICON_DIR = SCRIPT_DIR / "img"
EXPORT_LOG_Y_SCALE_VERSION = True
AGGREGATE_TEMPORAL_DELTA_OPERATIONS = True
AGGREGATED_TEMPORAL_DELTA_OPERATION = -1
Y_AXIS_TICK_LABEL_SIZE = 15

OVERWRITE_TOTAL_AGG_OPERATION_COUNT = False

for import_path in (PYTHON_DIR, VOLCANITE_SRC_DIR):
    if import_path.exists():
        sys.path.insert(0, str(import_path))

from operations_const import MAX_THREADS, make_cmap, operations_string
from volcanite.converter import read_hdf5
from common import volcanite_colors

try:
    from common import format_operation_label
except ImportError:
    def format_operation_label(value) -> str:
        label = str(value)
        for old, new in [
            ("txtytz", "tn"),
            ("tdxtdytdz", "td"),
            ("tltntstd", "t"),
            ("xyz", "n"),
            ("pnls", "o"),
        ]:
            label = label.replace(old, new)
        return label


RE_LOD = re.compile(r"^(?P<config>.+?)_currentFrame(?P<frame>\d{4})_lod_?(?P<lod>\d{2})\.hdf5$", re.IGNORECASE)
PLOT_LOCK = threading.Lock()


@dataclass
class FrameGroup:
    frame_id: int
    lod_files: dict[int, str] = field(default_factory=dict)

    @property
    def label(self) -> str:
        return f"f{self.frame_id:03d}"

    def sorted_lods(self) -> list[tuple[int, str]]:
        return sorted(self.lod_files.items())


@dataclass
class ConfigGroup:
    name: str
    frames: dict[int, FrameGroup] = field(default_factory=dict)

    def sorted_frames(self) -> list[FrameGroup]:
        return sorted(self.frames.values(), key=lambda group: group.frame_id)


OPERATION_META_FIELDS = [
    "dataset",
    "config",
    "frame_id",
    "lod_id",
]


def operation_label(op_index: int, op_name: str) -> str:
    return op_name if op_name else f"OP_{op_index:03d}"


def format_percent_tick(value: float, *, use_log_y_scale: bool) -> str:
    if not use_log_y_scale:
        return f"{value:.1f}%"
    if value == 0:
        return "0%"
    abs_value = abs(value)
    if abs_value >= 1:
        return f"{value:.1f}%"
    if abs_value >= 0.1:
        return f"{value:.2f}%"
    if abs_value >= 0.01:
        return f"{value:.3f}%"
    if abs_value >= 0.001:
        return f"{value:.4f}%"
    return f"{value:.2e}%"


def plot_operation(op_index: int, op_name: str | None = None) -> tuple[int, str]:
    name = op_name if op_name is not None else (
        operations_string[op_index] if 0 <= op_index < len(operations_string) else ""
    )
    if AGGREGATE_TEMPORAL_DELTA_OPERATIONS and name.upper().startswith("TEMPORAL_DELTA_"):
        return AGGREGATED_TEMPORAL_DELTA_OPERATION, "TEMPORAL_DELTA"
    return op_index, name


def operation_column(op_index: int) -> str:
    op_name = operations_string[op_index] if op_index < len(operations_string) else ""
    label = operation_label(op_index, op_name)
    label = re.sub(r"[^A-Za-z0-9]+", "_", label).strip("_").lower()
    return f"op_{op_index:03d}_{label}"


def operation_index_from_column(column: str) -> int | None:
    match = re.match(r"^op_(\d{3})(?:_|$)", column)
    return int(match.group(1)) if match else None


def operation_icon_path(op_index: int, op_name: str) -> Path | None:
    name = op_name.upper().strip()
    icon_name = None

    if name == "TEMPORAL_DELTA":
        icon_name = "op_temporal_delta.png"
    elif name == "PARENT":
        icon_name = "op_parent.png"
    elif name == "NEIGHBOR_X":
        icon_name = "op_neighbor_x.png"
    elif name == "NEIGHBOR_Y":
        icon_name = "op_neighbor_y.png"
    elif name == "NEIGHBOR_Z":
        icon_name = "op_neighbor_z.png"
    elif name == "PALETTE_ADV":
        icon_name = "op_palette.png"
    elif name == "PALETTE_LAST":
        icon_name = "op_palette_last.png"
    elif name == "PALETTE_D":
        icon_name = "op_palette_delta.png"
    elif name == "TEMPORAL_LAST":
        icon_name = "op_temporal_last.png"
    elif name == "TEMPORAL_NEIGHBOR_X":
        icon_name = "op_temporal_neighbor_x.png"
    elif name == "TEMPORAL_NEIGHBOR_Y":
        icon_name = "op_temporal_neighbor_y.png"
    elif name == "TEMPORAL_NEIGHBOR_Z":
        icon_name = "op_temporal_neighbor_z.png"
    elif name in ("STOP_BIT_BYTE"):
        icon_name = "op_stop.png"
    elif name in ("TEMPORAL_STOP_BIT_BYTE"):
        icon_name = "op_temporal_stop.png"
    else:
        match = re.match(r"TEMPORAL_DELTA_([XYZ])\s+D([2-5])$", name)
        if match:
            axis = match.group(1).lower()
            distance = match.group(2)
            icon_name = f"op_temporal_delta_{axis}_d{distance}.png"

    if not icon_name:
        return None

    path = OPERATION_ICON_DIR / icon_name
    return path if path.exists() else None


def add_operation_axis_icons(ax, all_ops: list[int], op_names: dict[int, str], *, y_offset: float = -0.08) -> None:
    ax.set_xticks(np.arange(len(all_ops)))
    ax.set_xticklabels([])
    ax.tick_params(axis="x", length=0)

    for i, op_index in enumerate(all_ops):
        op_name = op_names.get(op_index, "")
        icon_path = operation_icon_path(op_index, op_name)
        if icon_path:
            image = plt.imread(icon_path)
            image_box = OffsetImage(image, zoom=0.18)
            annotation = AnnotationBbox(
                image_box,
                (i, y_offset),
                xycoords=("data", "axes fraction"),
                frameon=False,
                box_alignment=(0.5, 1.0),
                pad=0,
            )
            annotation.set_clip_on(False)
            ax.add_artist(annotation)
        else:
            ax.text(
                i,
                y_offset,
                f"{op_index}",
                transform=ax.get_xaxis_transform(),
                ha="center",
                va="top",
                fontsize=8,
                clip_on=False,
            )


def log_plot_path(out_path: Path) -> Path:
    return out_path.with_name(f"{out_path.stem}_log{out_path.suffix}")


def apply_y_scale(ax, positive_values: list[float], *, use_log_y_scale: bool) -> None:
    if not use_log_y_scale:
        return

    nonzero_values = [value for value in positive_values if value > 0]
    if not nonzero_values:
        return

    ymin = min(nonzero_values) * 0.5
    ymax = max(nonzero_values) * 1.5
    ax.set_yscale("log")
    ax.set_ylim(max(ymin, 1e-12), ymax)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda value, _: f"{value:g}"))


def normalize_config_name(config_name: str) -> str:
    # Filenames encode the timestep twice, e.g.:
    # _f10_pnl..._currentFrame0009_lod_00.hdf5
    # The leading _f10 token is not part of the compression config.
    return re.sub(r"^_f\d+(?=_)", "", config_name)


def discover_operation_dirs(patterns: list[str]) -> list[Path]:
    operation_dirs: list[Path] = []
    for pattern in patterns:
        for match in glob.glob(pattern):
            path = Path(match)
            if path.is_dir():
                operation_dirs.append(path.resolve())

    return sorted(set(operation_dirs))


def group_operation_files(operation_dir: Path) -> dict[str, ConfigGroup]:
    configs: dict[str, ConfigGroup] = {}
    for path in operation_dir.glob("*.hdf5"):
        match = RE_LOD.search(path.name)
        if not match:
            continue

        config_name = normalize_config_name(match.group("config"))
        frame_id = int(match.group("frame"))
        lod_id = int(match.group("lod"))
        config = configs.setdefault(config_name, ConfigGroup(name=config_name))
        frame = config.frames.setdefault(frame_id, FrameGroup(frame_id=frame_id))
        frame.lod_files[lod_id] = str(path)

    return dict(sorted(configs.items()))


def count_config_markers(operation_dir: Path) -> int:
    config_names: set[str] = set()
    for path in operation_dir.glob("*.hdf5"):
        match = RE_LOD.search(path.name)
        if not match:
            continue
        if int(match.group("frame")) == 0 and int(match.group("lod")) == 0:
            config_names.add(normalize_config_name(match.group("config")))

    return len(config_names)


def parse_file(path: str) -> dict[int, int]:
    data = read_hdf5(path)
    if data is None:
        raise ValueError(f"read_hdf5 returned None for {path}")

    op_counts = np.asarray(data).ravel()
    n_ops = len(operations_string)
    n_input = op_counts.size

    if n_ops == 0:
        raise ValueError("operations_string is empty")

    if n_input == 0:
        return {}

    if n_input <= n_ops:
        folded_counts = op_counts
    elif n_input % n_ops == 0:
        folded_counts = op_counts.reshape(-1, n_ops).sum(axis=0)
    else:
        raise ValueError(
            f"Unsupported operation-count array size in {path}: "
            f"got {n_input}, expected <= {n_ops} or a multiple of {n_ops}."
        )

    return {i: int(count) for i, count in enumerate(folded_counts) if count}


def collect_operation_rows(operation_dir: Path, configs: dict[str, ConfigGroup]) -> list[dict[str, str | int]]:
    rows: list[dict[str, str | int]] = []
    dataset_name = operation_dir.parent.name

    for config_name, config in configs.items():
        for frame in config.sorted_frames():
            for lod_id, path in frame.sorted_lods():
                counts = parse_file(path)
                rows.append(
                    {
                        "dataset": dataset_name,
                        "config": config_name,
                        "frame_id": frame.frame_id,
                        "lod_id": lod_id,
                        "_counts": counts,
                    }
                )

    return rows


def write_operations_csv(rows: list[dict[str, str | int]], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(
        rows,
        key=lambda row: (
            int(row["frame_id"]),
            str(row["config"]),
            int(row["lod_id"]),
        ),
    )
    op_indices = sorted(
        {
            op_index
            for row in rows
            for op_index in row.get("_counts", {}).keys()
        }
    )
    fieldnames = OPERATION_META_FIELDS + [operation_column(op_index) for op_index in op_indices]

    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            counts = row.get("_counts", {})
            csv_row = {field: row.get(field, "") for field in OPERATION_META_FIELDS}
            for op_index in op_indices:
                csv_row[operation_column(op_index)] = counts.get(op_index, 0)
            writer.writerow(csv_row)


def read_operations_csv(csv_path: Path) -> list[dict[str, str]]:
    with csv_path.open("r", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def sorted_ops(count_dicts: list[dict[int, int]]) -> list[int]:
    totals: dict[int, int] = defaultdict(int)
    for counts in count_dicts:
        for op_index, count in counts.items():
            totals[op_index] += count
    return sorted(totals, key=totals.__getitem__, reverse=True)


def save_stacked_bar(
    *,
    all_ops: list[int],
    op_names: dict[int, str],
    series: list[tuple[str, dict[int, int]]],
    colours: list,
    title: str,
    out_path: Path,
    legend_title: str | None,
    overwrite: bool = False,
) -> None:
    def render(target_path: Path, *, use_log_y_scale: bool) -> None:
        if target_path.exists() and not overwrite:
            print(f"    [plot] skipped existing -> {target_path}")
            return

        with PLOT_LOCK:
            n_ops = len(all_ops)
            x = np.arange(n_ops)
            grand_total = sum(count for _, counts in series for count in counts.values())

            fig, ax = plt.subplots(figsize=(max(12, n_ops * 0.8), 7))
            bottoms = np.zeros(n_ops)
            plotted_values: list[float] = []

            for (label, counts), colour in zip(series, colours):
                heights = np.array([counts.get(op_index, 0) for op_index in all_ops], dtype=float)
                heights_pct = heights / grand_total * 100.0 if grand_total > 0 else heights
                plotted_values.extend(float(value) for value in heights_pct if value > 0)
                ax.bar(
                    x,
                    heights_pct,
                    bottom=bottoms,
                    color=colour,
                    label=label,
                    edgecolor="black",
                    linewidth=0.7,
                )
                bottoms += heights_pct

            apply_y_scale(ax, plotted_values, use_log_y_scale=use_log_y_scale)

            if USE_OPERATION_ICONS:
                add_operation_axis_icons(ax, all_ops, op_names)
            else:
                ax.set_xticks(x)
                ax.set_xticklabels(
                    [operation_label(op_index, op_names.get(op_index, "")) for op_index in all_ops],
                    rotation=45,
                    ha="right",
                    fontsize=9,
                )
            ax.yaxis.set_major_formatter(
                plt.FuncFormatter(lambda value, _: format_percent_tick(value, use_log_y_scale=use_log_y_scale))
            )
            ax.tick_params(axis="y", labelsize=Y_AXIS_TICK_LABEL_SIZE)
            ax.set_ylabel("Operation count")
            ax.set_xlabel("Operation")
            ax.set_title(f"{title} (log y)" if use_log_y_scale else title)

            if legend_title is not None:
                ncol = max(1, len(series) // 25)
                ax.legend(
                    title=legend_title,
                    bbox_to_anchor=(1.01, 1),
                    loc="upper left",
                    borderaxespad=0,
                    ncol=ncol,
                    fontsize=7,
                )

            fig.tight_layout()
            if USE_OPERATION_ICONS:
                fig.subplots_adjust(bottom=0.16)
            target_path.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(target_path, dpi=150, bbox_inches="tight")
            plt.close(fig)
        print(f"    [plot] saved -> {target_path}")

    render(out_path, use_log_y_scale=False)
    if EXPORT_LOG_Y_SCALE_VERSION:
        render(log_plot_path(out_path), use_log_y_scale=True)


def aggregate_rows(rows: list[dict[str, str | int]]) -> tuple[
    dict[str, dict[int, dict[int, dict[int, int]]]],
    dict[int, str],
]:
    by_config_frame_lod: dict[str, dict[int, dict[int, dict[int, int]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    )
    op_names: dict[int, str] = {}

    for row in rows:
        config_name = normalize_config_name(str(row["config"]))
        frame_id = int(row["frame_id"])
        lod_id = int(row["lod_id"])

        if "_counts" in row:
            for op_index, count in row["_counts"].items():
                source_op_index = int(op_index)
                source_op_name = operations_string[source_op_index] if 0 <= source_op_index < len(operations_string) else ""
                plot_op_index, plot_op_name = plot_operation(source_op_index, source_op_name)
                by_config_frame_lod[config_name][frame_id][lod_id][plot_op_index] += int(count)
                op_names[plot_op_index] = plot_op_name
            continue

        if "operation_index" in row:
            source_op_index = int(row["operation_index"])
            source_op_name = str(row["operation"])
            op_index, op_name = plot_operation(source_op_index, source_op_name)
            count = int(row["count"])
            by_config_frame_lod[config_name][frame_id][lod_id][op_index] += count
            op_names[op_index] = op_name
            continue

        for column, value in row.items():
            source_op_index = operation_index_from_column(column)
            if source_op_index is None or value in ("", None):
                continue
            count = int(value)
            if count == 0:
                continue
            source_op_name = operations_string[source_op_index] if 0 <= source_op_index < len(operations_string) else ""
            op_index, op_name = plot_operation(source_op_index, source_op_name)
            by_config_frame_lod[config_name][frame_id][lod_id][op_index] += count
            op_names[op_index] = op_name

    return by_config_frame_lod, op_names


def summed_counts(count_dicts: list[dict[int, int]]) -> dict[int, int]:
    combined: dict[int, int] = defaultdict(int)
    for counts in count_dicts:
        for op_index, count in counts.items():
            combined[op_index] += count
    return dict(combined)


def save_config_charts(
    *,
    config: ConfigGroup,
    by_frame_lod: dict[int, dict[int, dict[int, int]]],
    op_names: dict[int, str],
    out_dir: Path,
) -> dict[int, dict[int, int]]:
    frame_counts: dict[int, dict[int, int]] = {}
    config_display_name = display_config_name(config.name)

    for frame in config.sorted_frames():
        lod_counts = by_frame_lod.get(frame.frame_id, {})
        if not lod_counts:
            continue

        lod_ids = sorted(lod_counts)
        series = [(f"lod_{lod_id:02d}", dict(lod_counts[lod_id])) for lod_id in lod_ids]
        frame_counts[frame.frame_id] = summed_counts([dict(counts) for counts in lod_counts.values()])

        store_frame_plot = (
            not STORE_ONLY_EVERY_NTH_FRAME_PLOT
            or FRAME_PLOT_STRIDE <= 1
            or frame.frame_id % FRAME_PLOT_STRIDE == 0
        )
        if not store_frame_plot:
            print(f"    [frame {frame.label}] skipped plot by stride")
            continue

        lod_colours, _, _ = make_cmap(lod_ids)
        all_ops = sorted_ops([counts for _, counts in series])
        out_path = out_dir / f"{frame.label}_operations.png"
        save_stacked_bar(
            all_ops=all_ops,
            op_names=op_names,
            series=series,
            colours=lod_colours,
            title=f"Operation distribution - {config_display_name} {frame.label} (per LOD)",
            out_path=out_path,
            legend_title="LOD level",
        )
        print(f"    [frame {frame.label}] saved -> {out_path}")

    if frame_counts:
        total_counts = summed_counts(list(frame_counts.values()))
        series = [("total", total_counts)]
        all_ops = sorted_ops([counts for _, counts in series])
        out_path = out_dir / "total_operations_agg.png"
        save_stacked_bar(
            all_ops=all_ops,
            op_names=op_names,
            series=series,
            colours=[volcanite_colors[0]],
            title=f"Operation distribution - {config_display_name} (all frames aggregated)",
            out_path=out_path,
            legend_title=None,
            overwrite=OVERWRITE_TOTAL_AGG_OPERATION_COUNT,
        )
        print(f"    [total] saved -> {out_path}")

    return frame_counts


def save_timestep_stddev_plot(
    *,
    config_name: str,
    frame_counts: dict[int, dict[int, int]],
    op_names: dict[int, str],
    out_path: Path,
) -> None:
    frame_ids = sorted(frame_counts)
    if len(frame_ids) < 2:
        print(f"    [stddev] skipped: at least two time steps are required {out_path}", file=sys.stderr)
        return

    csv_path = out_path.with_suffix(".csv")
    log_out_path = log_plot_path(out_path)
    pngs_exist = out_path.exists() and (not EXPORT_LOG_Y_SCALE_VERSION or log_out_path.exists())
    if pngs_exist and csv_path.exists() and not OVERWRITE_TOTAL_AGG_OPERATION_COUNT:
        print(f"    [stddev] skipped existing -> {csv_path}")
        print(f"    [stddev] skipped existing -> {out_path}")
        if EXPORT_LOG_Y_SCALE_VERSION:
            print(f"    [stddev] skipped existing -> {log_out_path}")
        return

    all_ops = sorted_ops([frame_counts[frame_id] for frame_id in frame_ids])

    def stddev_for_frames(selected_frame_ids: list[int]) -> np.ndarray:
        if not selected_frame_ids:
            return np.zeros(len(all_ops))
        matrix = np.array(
            [[frame_counts[frame_id].get(op_index, 0) for op_index in all_ops] for frame_id in selected_frame_ids],
            dtype=float,
        )
        totals = matrix.sum(axis=1, keepdims=True)
        percentages = np.divide(matrix, totals, out=np.zeros_like(matrix), where=totals != 0) * 100.0
        return percentages.std(axis=0, ddof=0)

    stddev = stddev_for_frames(frame_ids)
    non_keyframe_ids = non_keyframe_frame_ids(config_name, frame_ids)
    stddev_without_keyframes = stddev_for_frames(non_keyframe_ids)

    order = np.argsort(stddev)[::-1]
    all_ops = [all_ops[i] for i in order]
    stddev = stddev[order]
    stddev_without_keyframes = stddev_without_keyframes[order]

    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "operation_index",
                "operation",
                "stddev_percentage_points",
                "stddev_without_keyframes_percentage_points",
            ],
        )
        writer.writeheader()
        for op_index, value, value_without_keyframes in zip(all_ops, stddev, stddev_without_keyframes):
            writer.writerow(
                {
                    "operation_index": op_index,
                    "operation": op_names.get(op_index, ""),
                    "stddev_percentage_points": f"{value:.8f}",
                    "stddev_without_keyframes_percentage_points": f"{value_without_keyframes:.8f}",
                }
            )

    def render_stddev(target_path: Path, *, use_log_y_scale: bool) -> None:
        if target_path.exists() and not OVERWRITE_TOTAL_AGG_OPERATION_COUNT:
            print(f"    [stddev] skipped existing -> {target_path}")
            return

        with PLOT_LOCK:
            fig, ax = plt.subplots(figsize=(max(12, len(all_ops) * 0.8), 6))
            x = np.arange(len(all_ops))
            bar_width = 0.36
            ax.bar(
                x - bar_width / 2,
                stddev_without_keyframes,
                width=bar_width,
                color=volcanite_colors[6],
                edgecolor="black",
                linewidth=0.7,
                label="Without keyframes",
            )
            ax.bar(
                x + bar_width / 2,
                stddev,
                width=bar_width,
                color=volcanite_colors[0],
                edgecolor="black",
                linewidth=0.7,
                label="All time steps",
            )
            apply_y_scale(
                ax,
                [float(value) for value in stddev_without_keyframes if value > 0]
                + [float(value) for value in stddev if value > 0],
                use_log_y_scale=use_log_y_scale,
            )
            if USE_OPERATION_ICONS:
                add_operation_axis_icons(ax, all_ops, op_names)
            else:
                ax.set_xticks(x)
                ax.set_xticklabels(
                    [operation_label(op_index, op_names.get(op_index, "")) for op_index in all_ops],
                    rotation=45,
                    ha="right",
                    fontsize=9,
                )
            ax.set_ylabel("Standard deviation (percentage points)")
            ax.tick_params(axis="y", labelsize=Y_AXIS_TICK_LABEL_SIZE)
            ax.set_xlabel("Operation")
            title = "Operation variability across time steps (LODs summed per frame)"
            ax.set_title(f"{title} (log y)" if use_log_y_scale else title)
            ax.grid(axis="y", color="#dddddd", linewidth=0.6)
            ax.legend(loc="upper right", fontsize=8)

            fig.tight_layout()
            if USE_OPERATION_ICONS:
                fig.subplots_adjust(bottom=0.16)
            target_path.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(target_path, dpi=150, bbox_inches="tight")
            plt.close(fig)
        print(f"    [stddev] saved -> {target_path}")

    render_stddev(out_path, use_log_y_scale=False)
    if EXPORT_LOG_Y_SCALE_VERSION:
        render_stddev(log_out_path, use_log_y_scale=True)
    print(f"    [stddev] saved -> {csv_path}")


def safe_path_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_") or "config"


def display_config_name(name: str) -> str:
    label = name.lstrip("_")
    match = re.match(r"(?P<operations>.+?)(?=_fs\d+tfs\d+_)(?P<rest>.*)$", label)
    if not match:
        return label

    return f"{format_operation_label(match.group('operations'))}{match.group('rest')}"


def non_keyframe_frame_ids(config_name: str, frame_ids: list[int]) -> list[int]:
    sorted_frame_ids = sorted(frame_ids)
    if "NoKF" in config_name:
        keyframe_positions = {0}
    elif "EquidistantKF" in config_name:
        keyframe_positions = set(range(0, len(sorted_frame_ids), 5))
    else:
        keyframe_positions = set()

    return [
        frame_id
        for position, frame_id in enumerate(sorted_frame_ids)
        if position not in keyframe_positions
    ]


def process_config_visualizations(
    *,
    config_name: str,
    config: ConfigGroup,
    by_frame_lod: dict[int, dict[int, dict[int, int]]],
    op_names: dict[int, str],
    out_dir: Path,
) -> None:
    config_out_dir = out_dir / safe_path_name(config_name)
    config_out_dir.mkdir(parents=True, exist_ok=True)
    print(f"  [config] {display_config_name(config_name)}")
    frame_counts = save_config_charts(
        config=config,
        by_frame_lod=by_frame_lod,
        op_names=op_names,
        out_dir=config_out_dir,
    )
    save_timestep_stddev_plot(
        config_name=config_name,
        frame_counts=frame_counts,
        op_names=op_names,
        out_path=config_out_dir / "operation_stddev_over_time_agg.png",
    )


def process_dataset(operation_dir: Path) -> None:
    # if not "tumor" in operation_dir._str:
    #     return
    configs = group_operation_files(operation_dir)
    if not configs:
        print(f"Skipping {operation_dir}: no matching operation HDF5 files found.", file=sys.stderr)
        return

    dataset_name = operation_dir.parent.name
    out_dir = OUTPUT_ROOT / dataset_name if OUTPUT_ROOT else operation_dir.parent / "visualizations"
    csv_path = out_dir / "operations.csv"
    out_dir.mkdir(parents=True, exist_ok=True)

    marker_count = count_config_markers(operation_dir)
    total_frames = sum(len(config.frames) for config in configs.values())
    total_lods = sum(len(frame.lod_files) for config in configs.values() for frame in config.frames.values())
    print(
        f"\nDataset {dataset_name}: {len(configs)} config(s), "
        f"{marker_count} currentFrame0000/lod00 marker file(s), "
        f"{total_frames} frame group(s), {total_lods} LOD file(s)"
    )

    if CONVERT_TO_CSV:
        if csv_path.exists():
            print(f"  [csv] using existing -> {csv_path}")
        else:
            rows = collect_operation_rows(operation_dir, configs)
            write_operations_csv(rows, csv_path)
            print(f"  [csv] saved -> {csv_path}")
        rows = read_operations_csv(csv_path)
        print(f"  [csv] reread -> {csv_path}")
    else:
        rows = collect_operation_rows(operation_dir, configs)
        print("  [csv] skipped; plotting directly from parsed HDF5 counters")

    by_config_frame_lod, op_names = aggregate_rows(rows)
    max_workers = min(len(configs), MAX_THREADS)
    print(f"  [configs] processing with {max_workers} worker thread(s)")
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(
                process_config_visualizations,
                config_name=config_name,
                config=config,
                by_frame_lod=by_config_frame_lod.get(config_name, {}),
                op_names=op_names,
                out_dir=out_dir,
            ): config_name
            for config_name, config in configs.items()
        }
        for future in as_completed(futures):
            config_name = futures[future]
            try:
                future.result()
            except Exception as exc:
                print(f"  [config] {config_name} ERROR: {exc}", file=sys.stderr)

    print(f"Dataset {dataset_name} done.")


def main() -> None:
    operation_dirs = discover_operation_dirs(INPUT_OPERATION_GLOBS)
    if not operation_dirs:
        print(
            "No operation directories found. "
            f"Input globs were: {', '.join(INPUT_OPERATION_GLOBS)}",
            file=sys.stderr,
        )
        sys.exit(1)

    print(
        f"Found {len(operation_dirs)} dataset(s). "
        f"Processing with up to {min(len(operation_dirs), MAX_THREADS)} worker slot(s)."
    )
    for operation_dir in operation_dirs:
        process_dataset(operation_dir)


if __name__ == "__main__":
    main()
