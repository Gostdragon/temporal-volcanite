import numpy as np
import pandas as pd

from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from common import *



# ---------------------------------------------------------------------------
# constants
# ---------------------------------------------------------------------------
KB_TO_BYTE = 1000.
MB_TO_BYTE = (KB_TO_BYTE*KB_TO_BYTE)
GB_TO_BYTE = (KB_TO_BYTE*KB_TO_BYTE * KB_TO_BYTE)
BYTE_TO_KB = (1./KB_TO_BYTE)
BYTE_TO_MB = (BYTE_TO_KB*BYTE_TO_KB)
BYTE_TO_GB = (BYTE_TO_KB*BYTE_TO_KB*BYTE_TO_KB)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

print("--------------\nPlotting dual-axis configuration comparison")
init_plots()

CSV_DIR = Path(f"../results/compression-temporal-eval/")
OUT_DIR = Path("../results/plots/")
CSV_FILENAME = "compression-temporal-eval.csv"
DATASET_COL = "Data Set"


SELECTED_DATASETS = [
    "spherical",
    "spherical_newpheno",
    "spherical_large",
    "synth20",
    "synth20b",
    "tumor"
]

BAR_LABEL_OFFSET = (18, 5)
LINE_LABEL_OFFSET = (-18, 5)

FIG_SIZE = (8.0, 6.0)
X_SPACING = 0.5
BAR_WIDTH = 0.42
Y_TOP_MARGIN = 1.15
AXIS_LABEL_SIZE = 18
AXIS_TICK_LABEL_SIZE = 24

DEFAULT_PLOT_CONFIG = {
    "name": "preapass-main",
    "configs": [
        {
        "name": "tmp_nibble",
        "filter": {
            "Freq-Sampling": "fs_1",
            "Temp-Freq-Sampling": "tfs_1",
            "Operations": "pxyzls",
            "Encoding Mode": "tmp-Nibble",
            "Keyframe Mode": "EquidistantKF",
            },
        },
        {
        "name": "tmp_byte",
        "filter": {
            "Freq-Sampling": "fs_1",
            "Temp-Freq-Sampling": "tfs_1",
            "Operations": "pxyzls",
            "Encoding Mode": "tmp-Byte",
            "Keyframe Mode": "EquidistantKF",
            },
        }
    ],
    "left_attr": "Compression Time Prepass [s]",
    "right_attr": "Compression Main [s]",
    "left_ylabel": "Prepass [s]",
    "right_ylabel": "Main [s]",
    "left_value_fmt": "{:.3f}",
    "right_value_fmt": "{:.3f}",
    "use_shared_y_scale": True,
    "show_bar_value_labels": False,
    "show_line_value_labels": False,
    "bar_axis": "right",
}

PLOT_CONFIGS = [
    # DEFAULT_PLOT_CONFIG,
{
    **DEFAULT_PLOT_CONFIG,
    "name": "prepass-header_bytes",
    "use_shared_y_scale": False,
    "right_attr": "CSGV Header Size [GB]",
    "right_ylabel": "Header [Bytes]",
    "right_value_fmt": "{:.0f}",
},
# {
#     **DEFAULT_PLOT_CONFIG,
#     "name": "prepass-header_bytes_trANS",
#     "configs": [
#         {
#             "name": "tmp_byte",
#             "filter": {
#                 "Freq-Sampling": "fs_1",
#                 "Temp-Freq-Sampling": "tfs_1",
#                 "Operations": "pxyzls",
#                 "Encoding Mode": "tmp-Byte",
#                 "Keyframe Mode": "EquidistantKF",
#             },
#         },
#         {
#             "name": "tmp_byte_trANS",
#             "filter": {
#                 "Freq-Sampling": "fs_1",
#                 "Temp-Freq-Sampling": "tfs_1",
#                 "Operations": "pxyzls",
#                 "Encoding Mode": "tmp-Byte-trANS",
#                 "Keyframe Mode": "EquidistantKF",
#             },
#         }
#     ],
#     "use_shared_y_scale": False,
#     "right_attr": "CSGV Header Size [GB]",
#     "right_ylabel": "Header [Bytes]",
#     "right_value_fmt": "{:.0f}",
# },
# {
#     **DEFAULT_PLOT_CONFIG,
#     "name": "prepass-header_bytes_trANS-tmp_ops",
#     "configs": [
#         {
#             "name": "tmp_byte",
#             "filter": {
#                 "Freq-Sampling": "fs_1",
#                 "Temp-Freq-Sampling": "tfs_1",
#                 "Operations": "pxyzlstltxtytztstdxtdytdz",
#                 "Encoding Mode": "tmp-Byte",
#                 "Keyframe Mode": "EquidistantKF",
#             },
#         },
#         {
#             "name": "tmp_byte_trANS",
#             "filter": {
#                 "Freq-Sampling": "fs_1",
#                 "Temp-Freq-Sampling": "tfs_1",
#                 "Operations": "pxyzlstltxtytztstdxtdytdz",
#                 "Encoding Mode": "tmp-Byte-trANS",
#                 "Keyframe Mode": "EquidistantKF",
#             },
#         }
#     ],
#     "use_shared_y_scale": False,
#     "right_attr": "CSGV Header Size [GB]",
#     "right_ylabel": "Header [Bytes]",
#     "right_value_fmt": "{:.0f}",
# },
# {
#     ** DEFAULT_PLOT_CONFIG,
#     "name": "prepass-time-subsampling",
#     "configs": [
#         {
#             "name": "tmp_byte",
#             "filter": {
#                 "Freq-Sampling": "fs_1",
#                 "Temp-Freq-Sampling": "tfs_1",
#                 "Operations": "pxyzlstltxtytztstdxtdytdz",
#                 "Encoding Mode": "tmp-Byte",
#                 "Keyframe Mode": "EquidistantKF",
#             },
#         },
#         {
#             "name": "tmp_byte_trANS",
#             "filter": {
#                 "Freq-Sampling": "fs_1",
#                 "Temp-Freq-Sampling": "tfs_1",
#                 "Operations": "pxyzlstltxtytztstdxtdytdz",
#                 "Encoding Mode": "tmp-Byte-trANS",
#                 "Keyframe Mode": "EquidistantKF",
#             },
#         }
#     ],
#     "use_shared_y_scale": False,
#     "right_attr": "CSGV Header Size [GB]",
#     "right_ylabel": "Header [Bytes]",
#     "right_value_fmt": "{:.0f}",
# },
    # Add more runs here, for example:
    # {
    #     **DEFAULT_PLOT_CONFIG,
    #     "name": "total-time",
    #     "left_attr": "Compression Time Total [s]",
    #     "right_attr": ["CSGV Size [GB]"],
    #     "left_ylabel": r"[s]",
    #     "right_ylabel": r"[GB]",
    #     "left_value_fmt": "{:.3f}",
    #     "right_value_fmt": "{:.5f}",
    # },
]

CONFIG_NAME = DEFAULT_PLOT_CONFIG["name"]

BAR_LABEL_BOX = {
    "boxstyle": "round,pad=0.2",
    "facecolor": "white",
    "edgecolor": volcanite_colors[0],
    "alpha": 0.9,
}

LINE_LABEL_BOX = {
    "boxstyle": "round,pad=0.2",
    "facecolor": "white",
    "edgecolor": volcanite_colors[2],
    "alpha": 0.9,
}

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
    merged_config = DEFAULT_PLOT_CONFIG.copy()
    merged_config.update(config)

    global CONFIG_NAME, CONFIGS
    global LEFT_ATTR, RIGHT_ATTR, LEFT_YLABEL, RIGHT_YLABEL
    global LEFT_VALUE_FMT, RIGHT_VALUE_FMT
    global USE_SHARED_Y_SCALE, SHOW_BAR_VALUE_LABELS, SHOW_LINE_VALUE_LABELS
    global BAR_AXIS

    CONFIG_NAME = merged_config["name"]
    CONFIGS = merged_config["configs"]
    LEFT_ATTR = merged_config["left_attr"]
    RIGHT_ATTR = merged_config["right_attr"]
    LEFT_YLABEL = merged_config["left_ylabel"]
    RIGHT_YLABEL = merged_config["right_ylabel"]
    LEFT_VALUE_FMT = merged_config["left_value_fmt"]
    RIGHT_VALUE_FMT = merged_config["right_value_fmt"]
    USE_SHARED_Y_SCALE = merged_config["use_shared_y_scale"]
    SHOW_BAR_VALUE_LABELS = merged_config["show_bar_value_labels"]
    SHOW_LINE_VALUE_LABELS = merged_config["show_line_value_labels"]
    BAR_AXIS = merged_config["bar_axis"]


def latex_text(value) -> str:
    return str(value).replace("_", r"\_")


def attr_label(attrs) -> str:
    if isinstance(attrs, str):
        return attrs
    return " + ".join(attrs)


def attr_value(row: pd.Series, attrs) -> float:
    if isinstance(attrs, str):
        return row[attrs]
    return row[attrs].sum()


def csv_file_for_dataset(dataset_dir: Path) -> Path:
    file = dataset_dir / CSV_FILENAME

    if not file.exists():
        raise ValueError(f"No regular CSV file found at '{file}'")

    return file


def read_csv_for_dataset(dataset_dir: Path) -> pd.DataFrame:
    file = csv_file_for_dataset(dataset_dir)
    data_df = pd.read_csv(file, comment="#", index_col=False)
    data_df.columns = data_df.columns.str.strip()
    data_df["_csv_order"] = np.arange(len(data_df))
    return data_df


def get_config_legend_string(config: dict) -> str:
    f = config["filter"]

    return (
        rf"{latex_text(format_plot_name(config['name']))}: "
        rf"$f_s=\mathrm{{{latex_text(f['Freq-Sampling'])}}}$, "
        rf"$t_f=\mathrm{{{latex_text(f['Temp-Freq-Sampling'])}}}$, "
        rf"{latex_text(format_operation_label(f['Operations']))}, "
        rf"{latex_text(format_attribute_value('Encoding Mode', f['Encoding Mode']))}, "
        rf"{latex_text(format_attribute_value('Keyframe Mode', f['Keyframe Mode']))}"
    )


def select_config_row(data_df: pd.DataFrame, dataset_name: str, config_filter: dict) -> pd.Series:
    """
    Selects the last matching row for a given dataset and configuration.
    """
    mask = data_df[DATASET_COL] == dataset_name

    for col, expected_value in config_filter.items():
        mask &= data_df[col] == expected_value

    matches = data_df[mask]

    if len(matches) == 0:
        raise ValueError(
            f"No row found for dataset '{dataset_name}' with filter {config_filter}"
        )

    if "_csv_order" in matches.columns:
        matches = matches.sort_values("_csv_order")

    if len(matches) > 1:
        print(
            f"  Warning: {len(matches)} rows found for dataset '{dataset_name}' "
            f"with filter {config_filter}. Using the first one."
        )

    return matches.iloc[0]


def build_plot_df_for_dataset(data_df: pd.DataFrame, dataset_name: str) -> pd.DataFrame:
    """
    Builds a compact dataframe for exactly one dataset.
    Each row corresponds to one configuration.
    """
    rows = []

    for config_index, config in enumerate(CONFIGS):
        row = select_config_row(data_df, dataset_name, config["filter"])

        rows.append({
            "Data Set": dataset_name,
            "Config Index": config_index,
            "Config Name": format_plot_name(config["name"]),
            attr_label(LEFT_ATTR): attr_value(row, LEFT_ATTR),
            attr_label(RIGHT_ATTR): attr_value(row, RIGHT_ATTR) if (RIGHT_ATTR != "CSGV Header Size [GB]") else attr_value(row, RIGHT_ATTR) * GB_TO_BYTE, # for converting GB to Bytes for CSGV Header Size [GB]
        })

    return pd.DataFrame(rows)



def add_value_labels(ax, x_positions, values, fmt="{:.6f}", y_offset_factor=0.01):
    """
    Adds numeric labels above bars.
    """
    y_min, y_max = ax.get_ylim()
    offset = (y_max - y_min) * y_offset_factor

    for x, value in zip(x_positions, values):
        if pd.isna(value):
            continue

        ax.text(
            x,
            value + offset,
            fmt.format(value),
            ha="center",
            va="bottom",
            fontsize=8,
            rotation=0,
        )


def percent_change(start_value, end_value):
    if pd.isna(start_value) or pd.isna(end_value) or start_value == 0:
        return None

    return ((end_value - start_value) / start_value) * 100


def format_change(start_value, end_value) -> str:
    change = percent_change(start_value, end_value)
    if change is None:
        return "n/a"

    if abs(change) < 0.005:
        return "0.0\\% change"

    direction = "increase" if change > 0 else "decrease"
    return rf"{abs(change):.1f}\% {direction}"


def export_ratio_legend(
    out_path: Path,
    dataset_name: str,
    config_names: list[str],
    left_label: str,
    left_values: np.ndarray,
    right_label: str,
    right_values: np.ndarray,
) -> None:
    if len(config_names) < 2:
        return

    first_index = 0
    second_index = 1
    first_config = config_names[first_index]
    second_config = config_names[second_index]

    lines = [
        rf"{latex_text(format_plot_name(dataset_name))}",
        rf"{latex_text(first_config)} to {latex_text(second_config)}:",
        rf"{latex_text(left_label)}: "
        + format_change(left_values[first_index], left_values[second_index]),
        rf"{latex_text(right_label)}: "
        + format_change(right_values[first_index], right_values[second_index]),
    ]

    ratio_fig = plt.figure(figsize=(8.0, 1.6))
    ratio_fig.text(
        0.02,
        0.98,
        "\n".join(lines),
        ha="left",
        va="top",
        fontsize=12,
    )
    save_plot(
        out_path.with_name(
            f"{out_path.stem}--{safe_filename(dataset_name)}--ratios.pdf"
        ),
        ratio_fig,
    )
    plt.close(ratio_fig)


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def run_plot_config(plot_config: dict) -> None:
    """Run the comparison plot export for one config across all CSV files."""
    apply_plot_config(plot_config)
    print(f"  Running config: {CONFIG_NAME}")

    legends_exported = False

    for dataset_dir in sorted(CSV_DIR.iterdir()):
        if not dataset_dir.is_dir():
            continue

        if not dataset_dir.stem in SELECTED_DATASETS:
            continue

        data_df = read_csv_for_dataset(dataset_dir)

        print(f"  Plotting {dataset_dir.stem}")

        plot_df = build_plot_df_for_dataset(data_df, dataset_dir.stem)

        if BAR_AXIS not in ["left", "right"]:
            raise ValueError("BAR_AXIS must be 'left' or 'right'")

        left_label = attr_label(LEFT_ATTR)
        right_label = attr_label(RIGHT_ATTR)

        left_values = plot_df[left_label].to_numpy(dtype=float)
        right_values = plot_df[right_label].to_numpy(dtype=float)

        config_names = plot_df["Config Name"].tolist()
        x = np.arange(len(config_names)) * X_SPACING

        fig, ax_left = plt.subplots(figsize=FIG_SIZE)
        ax_right = ax_left.twinx()

        bar_axis = ax_left if BAR_AXIS == "left" else ax_right
        line_axis = ax_right if BAR_AXIS == "left" else ax_left

        bar_values = left_values if BAR_AXIS == "left" else right_values
        line_values = right_values if BAR_AXIS == "left" else left_values
        bar_label = left_label if BAR_AXIS == "left" else right_label if RIGHT_ATTR != "CSGV Header Size [GB]" else left_label if BAR_AXIS == "left" else right_label.replace("[GB]", "[Bytes]") # for converting GB to Bytes for CSGV Header Size [GB]
        line_label = right_label if BAR_AXIS == "left" else left_label
        bar_value_fmt = LEFT_VALUE_FMT if BAR_AXIS == "left" else RIGHT_VALUE_FMT
        line_value_fmt = RIGHT_VALUE_FMT if BAR_AXIS == "left" else LEFT_VALUE_FMT

        # Selected bar attribute.
        bars = bar_axis.bar(
            x,
            bar_values,
            width=BAR_WIDTH,
            color=[volcanite_colors[i] for i in range(len(config_names))],
            edgecolor="black",
            linewidth=0.7,
            label=bar_label,
            zorder=2,
        )

        # Other attribute as line.
        line, = line_axis.plot(
            x,
            line_values,
            color=volcanite_colors[2],
            marker="o",
            markersize=7,
            linewidth=2.0,
            linestyle="-",
            label=line_label,
            zorder=5,
        )

        # Keep the line visible above the bars.
        line_axis.set_zorder(bar_axis.get_zorder() + 1)
        line_axis.patch.set_visible(False)

        ax_left.set_ylabel(LEFT_YLABEL, fontsize=AXIS_LABEL_SIZE)
        ax_right.set_ylabel(RIGHT_YLABEL, fontsize=AXIS_LABEL_SIZE)

        if USE_SHARED_Y_SCALE:
            shared_y_top = max(max(left_values), max(right_values)) * Y_TOP_MARGIN
            ax_left.set_ylim(bottom=0, top=shared_y_top)
            ax_right.set_ylim(bottom=0, top=shared_y_top)
        else:
            ax_left.set_ylim(bottom=0, top=max(left_values) * Y_TOP_MARGIN)
            ax_right.set_ylim(bottom=0, top=max(right_values) * Y_TOP_MARGIN)

        ax_left.set_xticks(x)
        ax_left.set_xticklabels(config_names, fontsize=AXIS_TICK_LABEL_SIZE)
        ax_left.tick_params(axis="y", labelsize=AXIS_TICK_LABEL_SIZE)
        ax_right.tick_params(axis="y", labelsize=AXIS_TICK_LABEL_SIZE)

        ax_left.grid(axis="y", alpha=0.3, zorder=0)

        # Value labels for bars.
        if SHOW_BAR_VALUE_LABELS:
            for bar, value in zip(bars, bar_values):
                bar_axis.annotate(
                    bar_value_fmt.format(value),
                    xy=(
                        bar.get_x() + bar.get_width() / 2,
                        bar.get_height(),
                    ),
                    xytext=BAR_LABEL_OFFSET,
                    textcoords="offset points",
                    ha="left",
                    va="bottom",
                    fontsize=8,
                    color=volcanite_colors[0],
                    bbox=BAR_LABEL_BOX,
                    annotation_clip=False,
                )

        # Value labels for line markers.
        if SHOW_LINE_VALUE_LABELS:
            for x_position, value in zip(x, line_values):
                line_axis.annotate(
                    line_value_fmt.format(value),
                    xy=(x_position, value),
                    xytext=LINE_LABEL_OFFSET,
                    textcoords="offset points",
                    ha="right",
                    va="bottom",
                    fontsize=8,
                    color=volcanite_colors[2],
                    bbox=LINE_LABEL_BOX,
                    annotation_clip=False,
                )

        # Attribute legend above the plot.
        attribute_handles = [bars, line] if BAR_AXIS == "left" else [line, bars]
        attribute_labels = [bar_label, line_label] if BAR_AXIS == "left" else [line_label, bar_label]

        fig.subplots_adjust(
            top=0.92,
            bottom=0.12,
            left=0.10,
            right=0.90,
        )

        out_path = OUT_DIR / f"{dataset_dir.stem}" / (
            f"comparison--{safe_filename(CONFIG_NAME)}"
            + (".pdf" if SHOW_BAR_VALUE_LABELS or SHOW_LINE_VALUE_LABELS else "-nolabel.pdf")
        )
        no_legend_out_path = out_path.with_name(f"{out_path.stem}--no-legends{out_path.suffix}")

        save_plot(no_legend_out_path, fig)
        export_ratio_legend(
            out_path=out_path,
            dataset_name=dataset_dir.stem,
            config_names=config_names,
            left_label=left_label,
            left_values=left_values,
            right_label=right_label,
            right_values=right_values,
        )

        fig.legend(
            handles=attribute_handles,
            labels=attribute_labels,
            loc="upper center",
            bbox_to_anchor=(0.5, 0.98),
            frameon=True,
            ncols=2,
        )

        # Detailed configuration legend below the plot.
        config_handles = [
            Patch(facecolor=volcanite_colors[i], edgecolor="black")
            for i in range(len(CONFIGS))
        ]

        config_labels = [
            get_config_legend_string(config)
            for config in CONFIGS
        ]

        if not legends_exported:
            bar_legend_handle = Patch(facecolor=volcanite_colors[0], edgecolor="black")
            line_legend_handle = Line2D(
                [0],
                [0],
                color=volcanite_colors[2],
                marker="o",
                markersize=7,
                linewidth=2.0,
                linestyle="-",
            )
            legend_attribute_handles = (
                [bar_legend_handle, line_legend_handle]
                if BAR_AXIS == "left"
                else [line_legend_handle, bar_legend_handle]
            )

            legend_fig = plt.figure(figsize=(12, 2.3))
            legend_fig.legend(
                handles=legend_attribute_handles,
                labels=attribute_labels,
                loc="upper center",
                bbox_to_anchor=(0.5, 0.90),
                frameon=True,
                ncols=2,
            )
            legend_fig.legend(
                handles=config_handles,
                labels=config_labels,
                title="Configurations",
                loc="lower center",
                bbox_to_anchor=(0.5, 0.05),
                frameon=False,
                ncols=1,
            )
            legend_out_path = OUT_DIR / (
                f"comparison--{safe_filename(CONFIG_NAME)}--legends.pdf"
            )
            save_plot(legend_out_path, legend_fig)
            plt.close(legend_fig)
            legends_exported = True

        fig.legend(
            handles=config_handles,
            labels=config_labels,
            title="Configurations",
            loc="lower center",
            bbox_to_anchor=(0.5, 0.02),
            frameon=False,
            ncols=1,
        )

        fig.subplots_adjust(
            top=0.82,
            bottom=0.28,
            left=0.10,
            right=0.90,
        )

        save_plot(out_path, fig)
        plt.close(fig)


for plot_config in PLOT_CONFIGS:
    run_plot_config(plot_config)
