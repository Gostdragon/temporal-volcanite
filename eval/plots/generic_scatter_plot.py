import random

import numpy as np
import pandas as pd

from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter

from common import *


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

print("--------------\nPlotting generic CSV scatter plots")
init_plots()

CSV_DIR = Path(f"../results/compression-temporal-eval/")
OUT_DIR = Path("../results/plots/")

ANNOTATION_RANDOM_SEED = 10
ANNOTATION_OFFSET_RANGE = (-10, 10)
ANNOTATION_MIN_ABS_OFFSET = 10
ANNOTATION_MAX_DISTANCE = 24
ANNOTATION_CANDIDATE_COUNT = 80
ANNOTATION_BBOX_PADDING = 2

POINT_SIZE = 50
POINT_ALPHA = 0.80
POINT_EDGE_COLOR = "red"
POINT_EDGE_WIDTH = 0.6

FIGURE_SIZE = (10, 7)
SHOW_GRID = True
SCALE_TICK_LABEL_SIZE = 20


DEFAULT_CONFIG = {
    "name": "compression-time-prepass",
    "x_attr": "CSGV Size [GB]",
    "y_attr": "Compression Time Prepass [s]",
    "x_label": "CSGV Size [GB]",
    "y_label": "Compression Time Prepass [s]",
    "include_filters": {"Freq-Sampling": "fs_1", "Temp-Freq-Sampling": "tfs_1",},
    "exclude_filters": {"Encoding Mode": "tmp-Nibble", "Keyframe Mode": "NoKF"},
    "group_by": "Encoding Mode",
    "annotate_by": "Operations",
    "use_log_x": True,
    "use_log_y": True,
    "exlude_dataset_from_log": {"spherical", "spherical_large", "synth20", "synth20b", "tumor", "spherical_newpheno"}
}

CONFIGS = [
    # DEFAULT_CONFIG,
    # {
    #     **DEFAULT_CONFIG,
    #     "name": "compression-time-total",
    #     "x_attr": "CSGV Size [GB]",
    #     "y_attr": "Compression Time Total [s]",
    #     "x_label": "CSGV Size [GB]",
    #     "y_label": "Compression Time Total [s]",
    #     "include_filters": {"Freq-Sampling": "fs_1", "Temp-Freq-Sampling": "tfs_1", },
    #     "exclude_filters": {"Encoding Mode": "tmp-Nibble", "Keyframe Mode": "NoKF"},
    #     "group_by": "Encoding Mode",
    #     "annotate_by": "Operations",
    #     "use_log_x": True,
    #     "use_log_y": False,
    #     "use_log_dataset": {"spherical_large", "spherical_newpheno", "synth20", "synth20b"}
    # },
    {
        **DEFAULT_CONFIG,
        "name": "time-prepass-compression-time",
        "x_attr": "Compression Main [s]",
        "y_attr": "Compression Time Prepass [s]",
        "x_label": "Compression Time Encoding  [s]",
        "y_label": "Compression Time Prepass [s]",
        "include_filters": {"Freq-Sampling": "fs_1", "Temp-Freq-Sampling": "tfs_1", },
        "exclude_filters": {"Encoding Mode": "tmp-Nibble", "Keyframe Mode": "NoKF"},
        "group_by": "Encoding Mode",
        "annotate_by": "Operations",
        "use_log_x": True,
        "use_log_y": True,
    },
    # {
    #     **DEFAULT_CONFIG,
    #     "name": "palette_duplicates_csgv_size",
    #     "x_attr": "CSGV Size [GB]",
    #     "y_attr": "Palette Duplicates avg",
    #     "x_label": "CSGV Size [GB]",
    #     "y_label": "Palette Duplicates avg",
    #     "include_filters": {"Freq-Sampling": "fs_1", "Temp-Freq-Sampling": "tfs_1", },
    #     "exclude_filters": {"Encoding Mode": "tmp-Nibble", "Keyframe Mode": "NoKF"},
    #     "group_by": "Encoding Mode",
    #     "annotate_by": "Operations",
    #     "use_log_x": True,
    #     "use_log_y": True,
    #     # "exlude_dataset_from_log": {"Tumor"}
    # },
    # {
    #     **DEFAULT_CONFIG,
    #     "name": "csgv_size_fs",
    #     "x_attr": "CSGV Size [GB]",
    #     "y_attr": "Freq-Sampling",
    #     "x_label": "CSGV Size [GB]",
    #     "y_label": "frequency subsampling factor",
    #     "include_filters": {"Temp-Freq-Sampling": "tfs_1", },
    #     "exclude_filters": {},
    #     "group_by": "Encoding Mode",
    #     "annotate_by": "Operations",
    #     "use_log_x": False,
    #     "use_log_y": False,
    #     "exlude_dataset_from_log": {"Tumor"}
    # },
    # {
    #     **DEFAULT_CONFIG,
    #     "name": "csgv_size_tfs",
    #     "x_attr": "CSGV Size [GB]",
    #     "y_attr": "Temp-Freq-Sampling",
    #     "x_label": "CSGV Size [GB]",
    #     "y_label": "frequency subsampling factor",
    #     "include_filters": {"Freq-Sampling": "fs_1"},
    #     "exclude_filters": {},
    #     "group_by": "Encoding Mode",
    #     "annotate_by": "Operations",
    #     "use_log_x": False,
    #     "use_log_y": False,
    #     "exlude_dataset_from_log": {"Tumor"}
    # },
    # Copy DEFAULT_CONFIG and override values to run more plots, for example:
    # {
    #     **DEFAULT_CONFIG,
    #     "name": "palette-duplicates",
    #     "y_attr": "Palette Duplicates avg",
    #     "y_label": r"Palette Duplicates avg",
    #     "use_log_y": True,
    # },
]

CONFIG_NAME = DEFAULT_CONFIG["name"]


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def safe_filename(value: str) -> str:
    """Return a filesystem-safe representation of a string."""
    return (
        str(value)
        .replace(" ", "_")
        .replace("/", "-")
        .replace("\\", "-")
        .replace("[", "")
        .replace("]", "")
        .replace("%", "pct")
    )


def apply_plot_config(config: dict) -> None:
    """Apply one plot config to the module-level plotting settings."""
    merged_config = DEFAULT_CONFIG.copy()
    merged_config.update(config)

    global CONFIG_NAME
    global X_ATTR, Y_ATTR, X_LABEL, Y_LABEL
    global INCLUDE_FILTERS, EXCLUDE_FILTERS, GROUP_BY, ANNOTATE_BY
    global USE_LOG_X, USE_LOG_Y
    global EXCLUDE_DATASET_FROM_LOG

    CONFIG_NAME = merged_config["name"]
    X_ATTR = merged_config["x_attr"]
    Y_ATTR = merged_config["y_attr"]
    X_LABEL = merged_config["x_label"]
    Y_LABEL = merged_config["y_label"]
    INCLUDE_FILTERS = merged_config["include_filters"]
    EXCLUDE_FILTERS = merged_config["exclude_filters"]
    GROUP_BY = (
        [merged_config["group_by"]]
        if isinstance(merged_config["group_by"], str)
        else list(merged_config["group_by"])
    )
    ANNOTATE_BY = merged_config["annotate_by"]
    USE_LOG_X = merged_config["use_log_x"]
    USE_LOG_Y = merged_config["use_log_y"]
    EXCLUDE_DATASET_FROM_LOG = merged_config["exlude_dataset_from_log"]


def scatter_output_stem() -> str:
    """Return the shared filename stem for the active plot config."""
    group_name = "-".join(GROUP_BY) if GROUP_BY else "ungrouped"

    return (
        f"scatter-"
        f"{safe_filename(group_name)}--"
        f"{safe_filename(X_ATTR)}__{safe_filename(Y_ATTR)}"
    )


def value_mask(series: pd.Series, expected) -> pd.Series:
    """
    Build a Boolean mask for one filter value.

    Scalars use exact equality. Lists, tuples, sets, Series, and NumPy arrays
    use membership testing.
    """
    if isinstance(expected, (list, tuple, set, pd.Series, np.ndarray)):
        return series.isin(list(expected))

    return series == expected


def apply_filters(
    data_df: pd.DataFrame,
    include_filters: dict,
    exclude_filters: dict,
) -> pd.DataFrame:
    """Apply inclusion and exclusion filters to the input dataframe."""
    filtered_df = data_df.copy()

    for column, expected in include_filters.items():
        if column not in filtered_df.columns:
            raise KeyError(
                f"Include-filter column '{column}' does not exist. "
                f"Available columns: {list(filtered_df.columns)}"
            )

        filtered_df = filtered_df[value_mask(filtered_df[column], expected)]

    for column, excluded in exclude_filters.items():
        if column not in filtered_df.columns:
            raise KeyError(
                f"Exclude-filter column '{column}' does not exist. "
                f"Available columns: {list(filtered_df.columns)}"
            )

        filtered_df = filtered_df[~value_mask(filtered_df[column], excluded)]

    return filtered_df


def prepare_numeric_columns(
    data_df: pd.DataFrame,
    x_attr: str,
    y_attr: str,
) -> pd.DataFrame:
    """Convert the selected comparison columns to numeric values."""
    if x_attr not in data_df.columns:
        raise KeyError(
            f"X attribute '{x_attr}' does not exist. "
            f"Available columns: {list(data_df.columns)}"
        )

    if y_attr not in data_df.columns:
        raise KeyError(
            f"Y attribute '{y_attr}' does not exist. "
            f"Available columns: {list(data_df.columns)}"
        )

    result_df = data_df.copy()
    result_df[x_attr] = pd.to_numeric(result_df[x_attr], errors="coerce")
    result_df[y_attr] = pd.to_numeric(result_df[y_attr], errors="coerce")

    invalid_rows = result_df[[x_attr, y_attr]].isna().any(axis=1)

    if invalid_rows.any():
        print(
            f"  Ignoring {invalid_rows.sum()} row(s) with non-numeric or "
            f"missing values in '{x_attr}' or '{y_attr}'."
        )

    return result_df[~invalid_rows]


def random_annotation_offset(rng: random.Random) -> tuple[float, float]:
    """Return a random label offset in screen-space points."""
    while True:
        offset_x = rng.uniform(*ANNOTATION_OFFSET_RANGE)
        offset_y = rng.uniform(*ANNOTATION_OFFSET_RANGE)

        if abs(offset_x) < ANNOTATION_MIN_ABS_OFFSET:
            offset_x = (
                ANNOTATION_MIN_ABS_OFFSET
                if offset_x >= 0
                else -ANNOTATION_MIN_ABS_OFFSET
            )

        if abs(offset_y) < ANNOTATION_MIN_ABS_OFFSET:
            offset_y = (
                ANNOTATION_MIN_ABS_OFFSET
                if offset_y >= 0
                else -ANNOTATION_MIN_ABS_OFFSET
            )

        if np.hypot(offset_x, offset_y) <= ANNOTATION_MAX_DISTANCE:
            break

    return offset_x, offset_y


def annotation_offset_candidates(rng: random.Random) -> list[tuple[float, float]]:
    """Build shuffled candidate offsets for greedy annotation placement."""
    offsets = [
        (dx, dy)
        for distance in (8, 12, 16, 20, 24)
        for dx, dy in (
            (distance, distance),
            (distance, -distance),
            (-distance, distance),
            (-distance, -distance),
            (distance, 0),
            (-distance, 0),
            (0, distance),
            (0, -distance),
        )
        if np.hypot(dx, dy) <= ANNOTATION_MAX_DISTANCE
    ]

    offsets.extend(
        random_annotation_offset(rng)
        for _ in range(ANNOTATION_CANDIDATE_COUNT)
    )
    rng.shuffle(offsets)

    return offsets


def bbox_overlap_area(bbox_a, bbox_b) -> float:
    """Return the overlap area of two display-coordinate bounding boxes."""
    overlap_width = max(0, min(bbox_a.x1, bbox_b.x1) - max(bbox_a.x0, bbox_b.x0))
    overlap_height = max(0, min(bbox_a.y1, bbox_b.y1) - max(bbox_a.y0, bbox_b.y0))

    return overlap_width * overlap_height


def format_tick_value(value: float) -> str:
    """Format an extra tick label without changing Matplotlib's major labels."""
    return f"{value:g}"


def first_visible_unlabeled_tick(ax, axis: str) -> float | None:
    """Return the first visible minor tick before the first visible major tick."""
    if axis == "x":
        lower, upper = ax.get_xlim()
        major_ticks = ax.get_xticks(minor=False)
        minor_ticks = ax.get_xticks(minor=True)
    else:
        lower, upper = ax.get_ylim()
        major_ticks = ax.get_yticks(minor=False)
        minor_ticks = ax.get_yticks(minor=True)

    visible_major_ticks = np.array([
        tick for tick in major_ticks
        if lower <= tick <= upper
    ])
    visible_minor_ticks = np.array([
        tick for tick in minor_ticks
        if lower <= tick <= upper
    ])

    if len(visible_minor_ticks) == 0:
        return None

    if len(visible_major_ticks) == 0:
        return float(np.min(visible_minor_ticks))

    first_major_tick = np.min(visible_major_ticks)
    unlabeled_ticks_before_first_major = visible_minor_ticks[
        visible_minor_ticks < first_major_tick
    ]

    if len(unlabeled_ticks_before_first_major) == 0:
        return None

    return float(np.min(unlabeled_ticks_before_first_major))


def first_visible_tick_label(ax, axis: str, value: float) -> str:
    """Label only the first visible unlabeled tick."""
    first_tick = first_visible_unlabeled_tick(ax, axis)

    if first_tick is None or not np.isclose(value, first_tick):
        return ""

    return format_tick_value(value)


def label_first_visible_unlabeled_tick(ax, axis: str) -> None:
    """Add one minor-tick label at the lower visible edge of a cropped axis."""
    if axis == "x":
        ax.xaxis.set_minor_formatter(
            FuncFormatter(lambda value, _: first_visible_tick_label(ax, axis, value))
        )
    else:
        ax.yaxis.set_minor_formatter(
            FuncFormatter(lambda value, _: first_visible_tick_label(ax, axis, value))
        )


def annotate_points(
    ax,
    data_df: pd.DataFrame,
    x_attr: str,
    y_attr: str,
    annotation_column: str,
) -> None:
    """Add one text label next to every plotted point."""
    if annotation_column not in data_df.columns:
        raise KeyError(
            f"Annotation column '{annotation_column}' does not exist. "
            f"Available columns: {list(data_df.columns)}"
        )

    rng = random.Random(ANNOTATION_RANDOM_SEED)
    fig = ax.figure
    placed_bboxes = []

    for _, row in data_df.iterrows():
        text = format_attribute_value(annotation_column, row[annotation_column])
        annotation = ax.annotate(
            text,
            xy=(row[x_attr], row[y_attr]),
            xytext=(ANNOTATION_MIN_ABS_OFFSET, ANNOTATION_MIN_ABS_OFFSET),
            textcoords="offset points",
            fontsize=15,
            alpha=0.85,
        )
        candidates = annotation_offset_candidates(rng)
        best_offset = candidates[0]
        best_bbox = None
        best_overlap_area = float("inf")

        for offset in candidates:
            annotation.set_position(offset)
            fig.canvas.draw()
            renderer = fig.canvas.get_renderer()
            bbox = annotation.get_window_extent(renderer).padded(
                ANNOTATION_BBOX_PADDING
            )
            overlap_area = sum(
                bbox_overlap_area(bbox, placed_bbox)
                for placed_bbox in placed_bboxes
            )

            if overlap_area == 0:
                best_offset = offset
                best_bbox = bbox
                break

            if overlap_area < best_overlap_area:
                best_offset = offset
                best_bbox = bbox
                best_overlap_area = overlap_area

        annotation.set_position(best_offset)

        if best_bbox is None:
            fig.canvas.draw()
            renderer = fig.canvas.get_renderer()
            best_bbox = annotation.get_window_extent(renderer).padded(
                ANNOTATION_BBOX_PADDING
            )

        placed_bboxes.append(best_bbox)


def plot_scatter(
    data_df: pd.DataFrame,
    title: str,
    show_legend: bool = True,
):
    """Create one scatter plot for all remaining rows."""
    fig, ax = plt.subplots(figsize=FIGURE_SIZE)

    if not GROUP_BY:
        ax.scatter(
            data_df[X_ATTR],
            data_df[Y_ATTR],
            s=POINT_SIZE,
            alpha=POINT_ALPHA,
            edgecolor=POINT_EDGE_COLOR,
            linewidth=POINT_EDGE_WIDTH,
        )
    else:
        missing_group_columns = [
            column for column in GROUP_BY
            if column not in data_df.columns
        ]

        if missing_group_columns:
            raise KeyError(
                f"Group column(s) {missing_group_columns} do not exist. "
                f"Available columns: {list(data_df.columns)}"
            )

        grouped = data_df.groupby(
            GROUP_BY,
            dropna=False,
            sort=False,
        )

        for group_index, (group_key, group_df) in enumerate(grouped):
            if len(GROUP_BY) == 1:
                group_values = (group_key,)
            else:
                group_values = tuple(group_key)

            group_label = ", ".join(
                f"{column}={format_attribute_value(column, value)}"
                for column, value in zip(GROUP_BY, group_values)
            )

            ax.scatter(
                group_df[X_ATTR],
                group_df[Y_ATTR],
                s=POINT_SIZE,
                alpha=POINT_ALPHA,
                edgecolor=POINT_EDGE_COLOR,
                linewidth=POINT_EDGE_WIDTH,
                color=volcanite_colors[group_index % len(volcanite_colors)],
                label=group_label,
            )

        if show_legend:
            ax.legend(
                title=", ".join(GROUP_BY),
                loc="best",
                frameon=True,
            )

    ax.set_title(title)

    use_log_x = USE_LOG_X and (
        data_df["Data Set"].values[0] not in EXCLUDE_DATASET_FROM_LOG
    )
    use_log_y = USE_LOG_Y and (
        data_df["Data Set"].values[0] not in EXCLUDE_DATASET_FROM_LOG
    )

    if use_log_x:
        ax.set_xscale("log")

    if use_log_y:
        ax.set_yscale("log")

    if SHOW_GRID:
        ax.grid(True, alpha=0.3)

    if use_log_x:
        label_first_visible_unlabeled_tick(ax, "x")
    if use_log_y:
        label_first_visible_unlabeled_tick(ax, "y")

    ax.set_xlabel(X_LABEL)
    ax.set_ylabel(Y_LABEL)

    ax.tick_params(axis="both", which="major", labelsize=SCALE_TICK_LABEL_SIZE)
    ax.tick_params(axis="both", which="minor", labelsize=SCALE_TICK_LABEL_SIZE)

    fig.tight_layout()

    if ANNOTATE_BY is not None:
        annotate_points(
            ax,
            data_df,
            X_ATTR,
            Y_ATTR,
            ANNOTATE_BY,
        )

    return fig


def plot_legend(labels: list[str]):
    """Create a standalone figure that only contains the scatter legend."""
    fig = plt.figure(constrained_layout=True)
    handles = [
        Line2D(
            [0],
            [0],
            marker="o",
            linestyle="",
            markersize=POINT_SIZE ** 0.5,
            markerfacecolor=volcanite_colors[index % len(volcanite_colors)],
            markeredgecolor=POINT_EDGE_COLOR,
            markeredgewidth=POINT_EDGE_WIDTH,
            alpha=POINT_ALPHA,
        )
        for index, _ in enumerate(labels)
    ]

    fig.legend(
        handles,
        labels,
        title=", ".join(GROUP_BY),
        loc="center",
        frameon=True,
        ncols=min(3, max(1, len(labels))),
    )

    return fig


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

OUT_DIR.mkdir(parents=True, exist_ok=True)

def run_config(config: dict) -> None:
    """Run the scatter plot export for one config across all CSV files."""
    apply_plot_config(config)
    print(f"  Running config: {CONFIG_NAME}")

    legend_path = OUT_DIR / f"{scatter_output_stem()}--legend.pdf"
    legend_exported = False

    for file in CSV_DIR.rglob("*.csv"):
        if "RatioKF" in file.stem:
            continue
        print(f"  Reading {file}")
        if file.parent.stem != "tumor":
            continue
        data_df = pd.read_csv(
            file,
            comment="#",
            index_col=False,
        )
        data_df.columns = data_df.columns.str.strip()

        filtered_df = apply_filters(
            data_df,
            INCLUDE_FILTERS,
            EXCLUDE_FILTERS,
        )

        filtered_df = prepare_numeric_columns(
            filtered_df,
            X_ATTR,
            Y_ATTR,
        )

        if filtered_df.empty:
            print(f"  Skipping {file}: no rows remain after filtering.")
            continue

        print(
            f"  Plotting {len(filtered_df)} of {len(data_df)} row(s) "
            f"from {file.name}"
        )

        # title = f"{file.parent.stem}"
        # title = format_plot_name(CONFIG_NAME)

        fig = plot_scatter(
            filtered_df,
            ""
        )

        out_path = OUT_DIR / f"{safe_filename(file.parent.stem)}" / (
            f"{scatter_output_stem()}.pdf"
        )

        save_plot(out_path, fig)

        _, legend_labels = fig.axes[0].get_legend_handles_labels()
        plt.close(fig)

        fig_no_legend = plot_scatter(
            filtered_df,
            "",
            show_legend=False,
        )

        no_legend_path = OUT_DIR / f"{safe_filename(file.parent.stem)}" / (
            f"{scatter_output_stem()}--no-legend.pdf"
        )

        save_plot(no_legend_path, fig_no_legend)
        plt.close(fig_no_legend)

        if legend_labels and not legend_exported:
            fig_legend = plot_legend(legend_labels)

            save_plot(legend_path, fig_legend)
            plt.close(fig_legend)
            legend_exported = True


for config in CONFIGS:
    run_config(config)
