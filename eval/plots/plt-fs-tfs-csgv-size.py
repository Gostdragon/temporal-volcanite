import re
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from common import *


print("--------------\nPlotting fs/tfs CSGV size bars")
init_plots()

CSV_DIR = Path("../results/compression-temporal-eval/")
OUT_DIR = Path("../results/plots/")
TABLE_OUT_PATH = Path("../results/tables/tab-fs-tfs-csgv-size-ratios.tex")

SELECTED_DATASETS = [
    "spherical",
    "spherical_newpheno",
    "spherical_large",
    "synth20",
    "synth20b",
    "tumor",
]

REPLACE_NAMES = {
    "spherical": "Spherical",
    "spherical_newpheno": "Spherical newpheno",
    "spherical_large": "Spherical large",
    "synth20": "Synth",
    "synth20b": "Synth big",
    "tumor": "Tumor",
}

ENCODERS = ["tmp-Byte", "tmp-Byte-trANS"]
ENCODER_LABELS = [format_encoder_label(encoder) for encoder in ENCODERS]
KEYFRAME_MODE = "EquidistantKF"
OPERATION = "ot"
PREPASS_LINE_ENCODER = "tmp_byte_trANS"
PAIR_COMPARISON_NAME = "fs1_tfs1-vs-fs8_tfs3"
PAIR_COMPARISON_VALUES = [(1, 1), (8, 3)]
PAIR_COMPARISONS = [
    {
        "name": PAIR_COMPARISON_NAME,
        "values": PAIR_COMPARISON_VALUES,
        "datasets": SELECTED_DATASETS,
    },
    {
        "name": "fs1_tfs1-vs-fs1_tfs37",
        "values": [(1, 1), (1, 37)],
        "datasets": [ "synth20", "synth20b"],
    },
    {
        "name": "fs1_tfs1-vs-fs1_tfs90",
        "values": [(1, 1), (1, 90)],
        "datasets": ["spherical_large"],
    },
    {
        "name": "fs1_tfs1-vs-fs1_tfs20",
        "values": [(1, 1), (1, 20)],
        "datasets": ["tumor"],
    },
    {
        "name": "fs1_tfs1-vs-fs1_tfs9",
        "values": [(1, 1), (1, 9)],
        "datasets": ["spherical_newpheno", "spherical"],
    },

    # Add additional pair comparisons here. Restrict "datasets" to the data sets
    # where the pair exists, for example:
    # {
    #     "name": "fs1_tfs1-vs-fs1_tfs9",
    #     "values": [(1, 1), (1, 9)],
    #     "datasets": ["spherical", "spherical_newpheno", "synth20", "synth20b"],
    # },
]

SHOW_BAR_VALUE_LABELS = False
SHOW_PREPASS_VALUE_LABELS = False

# Select exact plots that should use a logarithmic y-axis.
# Each entry is (dataset_id, fixed_column, fixed_value), where fixed_column is
# either "fs" or "tfs". Examples:
LOG_PLOTS = {
    # ("spherical", "fs", 1),
    # ("spherical", "tfs", 1),
    # ("spherical_newpheno", "fs", 1),
    # ("spherical_newpheno", "tfs", 1),
    # ("spherical_large", "fs", 1),
    # ("spherical_large", "tfs", 1),
    # ("synth20", "fs", 1),
    # ("synth20", "tfs", 1),
    # ("synth20b", "fs", 1),
    # ("synth20b", "tfs", 1),
    # ("tumor", "fs", 1),
    # ("tumor", "tfs", 1),
    #
    # ("spherical", "pairs", PAIR_COMPARISON_NAME),
    # ("spherical", "pairs", "fs1_tfs1-vs-fs1_tfs9"),
    # ("spherical_newpheno", "pairs", PAIR_COMPARISON_NAME),
    # ("spherical_large", "pairs", PAIR_COMPARISON_NAME),
    # ("synth20", "pairs", PAIR_COMPARISON_NAME),
    # ("synth20b", "pairs", PAIR_COMPARISON_NAME),
    # ("tumor", "pairs", PAIR_COMPARISON_NAME),
}
# LOG_PLOTS = set()

FIG_SIZE = (7.0, 4.2)
BAR_WIDTH = 0.36
Y_TOP_MARGIN = 1.12
ALLOW_LOWER_VALUE_CUTOFF = True
LOWER_VALUE_CUTOFF_MAX_RATIO = 1.25
LOWER_VALUE_CUTOFF_MARGIN = 0.02
MAX_TFS_FOR_FS1_PLOT = 9

BAR_VALUE_FMT = "{:.6f}"
PREPASS_VALUE_FMT = "{:.2f}"
AXIS_LABEL_SIZE = 18
AXIS_TICK_LABEL_SIZE = 16
LEGEND_FIG_SIZE = (7.0, 0.75)


def replace_name(value) -> str:
    return REPLACE_NAMES.get(str(value), str(value))


def safe_filename(value: str) -> str:
    return (
        str(value)
        .replace(" ", "_")
        .replace("/", "-")
        .replace("\\", "-")
        .replace("[", "")
        .replace("]", "")
        .replace("%", "pct")
    )


def latex_text(value) -> str:
    return str(value).replace("_", r"\_")


def latex_escape(value) -> str:
    return (
        str(value)
        .replace("\\", r"\textbackslash{}")
        .replace("&", r"\&")
        .replace("%", r"\%")
        .replace("$", r"\$")
        .replace("#", r"\#")
        .replace("_", r"\_")
        .replace("{", r"\{")
        .replace("}", r"\}")
    )


def sampling_index(value: str, prefix: str) -> int:
    match = re.fullmatch(rf"{prefix}_(\d+)", str(value))
    if match is None:
        raise ValueError(f"Expected {prefix}_i sampling value, got {value!r}")

    return int(match.group(1))


def build_plot_df(data_df: pd.DataFrame) -> pd.DataFrame:
    required_columns = [
        "Operations",
        "Encoding Mode",
        "Keyframe Mode",
        "Freq-Sampling",
        "Temp-Freq-Sampling",
        "CSGV Size [GB]",
        "Compression Time Prepass [s]",
    ]
    missing_columns = [
        column for column in required_columns if column not in data_df.columns
    ]
    if missing_columns:
        raise ValueError(f"Missing required columns: {missing_columns}")

    data_df = data_df.copy()
    data_df["Operation Label"] = data_df["Operations"].map(format_operation_label)
    data_df = data_df[
        data_df["Encoding Mode"].isin(ENCODERS)
        & (data_df["Keyframe Mode"] == KEYFRAME_MODE)
        & (data_df["Operation Label"] == OPERATION)
    ].copy()

    data_df["Encoder"] = data_df["Encoding Mode"].map(format_encoder_label)
    data_df["fs"] = data_df["Freq-Sampling"].map(
        lambda value: sampling_index(value, "fs")
    )
    data_df["tfs"] = data_df["Temp-Freq-Sampling"].map(
        lambda value: sampling_index(value, "tfs")
    )
    data_df["csgv_size"] = data_df["CSGV Size [GB]"]
    data_df["prepass_time"] = data_df["Compression Time Prepass [s]"]

    return data_df


def export_encoder_legend() -> None:
    handles = [
        Patch(
            facecolor=volcanite_colors[index],
            edgecolor="black",
            linewidth=0.7,
        )
        for index, _ in enumerate(ENCODER_LABELS)
    ]
    handles.append(
        Line2D(
            [0],
            [0],
            color=volcanite_colors[2],
            marker="o",
            markersize=4,
            linewidth=1.4,
            linestyle="-",
        )
    )

    labels = [latex_text(label) for label in ENCODER_LABELS]
    labels.append(rf"Prepass {latex_text(PREPASS_LINE_ENCODER)}")

    legend_fig = plt.figure(figsize=LEGEND_FIG_SIZE)
    legend_fig.legend(
        handles=handles,
        labels=labels,
        loc="center",
        frameon=False,
        ncols=len(labels),
    )
    save_plot(OUT_DIR / "fs-tfs-csgv-size--legend.pdf", legend_fig)
    plt.close(legend_fig)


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


def value_at(values: list, index: int):
    if index >= len(values):
        return np.nan

    return values[index]


def export_ratio_legend(
    out_path: Path,
    title: str,
    x_labels: list[str],
    encoder_size_values: dict[str, list],
    prepass_values: list,
) -> None:
    if len(x_labels) < 2:
        return

    first_index = 0
    last_index = len(x_labels) - 1
    first_label = x_labels[first_index]
    last_label = x_labels[last_index]

    lines = [
        rf"{latex_text(title)}",
        rf"Prepass {latex_text(PREPASS_LINE_ENCODER)} "
        rf"({latex_text(first_label)} to {latex_text(last_label)}): "
        + format_change(
            value_at(prepass_values, first_index),
            value_at(prepass_values, last_index),
        ),
    ]

    for encoder_label in ENCODER_LABELS:
        values = encoder_size_values.get(encoder_label, [])
        lines.append(
            rf"Size {latex_text(encoder_label)} "
            rf"({latex_text(first_label)} to {latex_text(last_label)}): "
            + format_change(
                value_at(values, first_index),
                value_at(values, last_index),
            )
        )

    if len(ENCODER_LABELS) >= 2:
        baseline_encoder = ENCODER_LABELS[0]
        comparison_encoder = ENCODER_LABELS[1]
        baseline_values = encoder_size_values.get(baseline_encoder, [])
        comparison_values = encoder_size_values.get(comparison_encoder, [])

        lines.append(
            rf"{latex_text(baseline_encoder)} to "
            rf"{latex_text(comparison_encoder)}:"
        )
        for index, label in enumerate(x_labels):
            lines.append(
                rf"{latex_text(label)}: "
                + format_change(
                    value_at(baseline_values, index),
                    value_at(comparison_values, index),
                )
            )

    legend_height = max(1.6, 0.28 * len(lines))
    ratio_fig = plt.figure(figsize=(8.0, legend_height))
    ratio_fig.text(
        0.02,
        0.98,
        "\n".join(lines),
        ha="left",
        va="top",
        fontsize=12,
    )
    save_plot(out_path.with_name(f"{out_path.stem}--ratios.pdf"), ratio_fig)
    plt.close(ratio_fig)


def format_table_change(start_value, end_value) -> str:
    change = percent_change(start_value, end_value)
    if change is None:
        return "-"

    if abs(change) < 0.005:
        return r"0.0\%"

    direction = "increase" if change > 0 else "decrease"
    return rf"{abs(change):.1f}\% {direction}"


def format_table_float(value, fmt="{:.6f}") -> str:
    if pd.isna(value):
        return "-"

    return fmt.format(value)


def metric_for_config(
    data_df: pd.DataFrame,
    fs_value: int,
    tfs_value: int,
    encoder_label: str,
    metric_column: str,
):
    matches = data_df[
        (data_df["fs"] == fs_value)
        & (data_df["tfs"] == tfs_value)
        & (data_df["Encoder"] == encoder_label)
    ]
    if matches.empty:
        return np.nan

    return matches.iloc[0][metric_column]


def write_ratio_table(dataset_dfs: dict[str, pd.DataFrame]) -> None:
    TABLE_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    with open(TABLE_OUT_PATH, "w") as file:
        file.write("\\begin{tabular}{lrr|rrrr|rrrr|rr}\n")
        file.write(
            "Data Set & fs & tfs "
            f"& \\multicolumn{{4}}{{c|}}{{{latex_escape(ENCODER_LABELS[0])}}} "
            f"& \\multicolumn{{4}}{{c|}}{{{latex_escape(ENCODER_LABELS[1])}}} "
            "& \\multicolumn{2}{c}{Encoder ratio} \\\\\n"
        )
        file.write(
            " & & "
            "& Size & $\\Delta$Size & Prepass & $\\Delta$Prepass "
            "& Size & $\\Delta$Size & Prepass & $\\Delta$Prepass "
            "& Size & Prepass \\\\\n"
        )
        file.write("\\midrule\n")

        first_dataset = True
        for dataset_id in SELECTED_DATASETS:
            if dataset_id not in dataset_dfs:
                continue

            data_df = dataset_dfs[dataset_id]
            if data_df.empty:
                continue

            if not first_dataset:
                file.write("\\midrule\n")
            first_dataset = False

            configs = (
                data_df[["fs", "tfs"]]
                .drop_duplicates()
                .sort_values(["fs", "tfs"])
                .itertuples(index=False, name=None)
            )

            first_row_for_dataset = True
            for fs_value, tfs_value in configs:
                row_values = []
                encoder_metrics = {}

                for encoder_label in ENCODER_LABELS:
                    size = metric_for_config(
                        data_df, fs_value, tfs_value, encoder_label, "csgv_size"
                    )
                    prepass = metric_for_config(
                        data_df, fs_value, tfs_value, encoder_label, "prepass_time"
                    )
                    baseline_size = metric_for_config(
                        data_df, 1, 1, encoder_label, "csgv_size"
                    )
                    baseline_prepass = metric_for_config(
                        data_df, 1, 1, encoder_label, "prepass_time"
                    )
                    encoder_metrics[encoder_label] = {
                        "size": size,
                        "prepass": prepass,
                    }
                    row_values.extend(
                        [
                            format_table_float(size),
                            format_table_change(baseline_size, size),
                            format_table_float(prepass, "{:.3f}"),
                            format_table_change(baseline_prepass, prepass),
                        ]
                    )

                baseline_encoder = ENCODER_LABELS[0]
                comparison_encoder = ENCODER_LABELS[1]
                size_ratio = format_table_change(
                    encoder_metrics[baseline_encoder]["size"],
                    encoder_metrics[comparison_encoder]["size"],
                )
                prepass_ratio = format_table_change(
                    encoder_metrics[baseline_encoder]["prepass"],
                    encoder_metrics[comparison_encoder]["prepass"],
                )

                dataset_name = (
                    latex_escape(replace_name(dataset_id))
                    if first_row_for_dataset
                    else ""
                )
                file.write(
                    dataset_name
                    + f" & {fs_value} & {tfs_value} & "
                    + " & ".join(row_values)
                    + f" & {size_ratio} & {prepass_ratio} \\\\\n"
                )
                first_row_for_dataset = False

        file.write("\\end{tabular}\n")


def plot_sampling_bars(
    data_df: pd.DataFrame,
    dataset_id: str,
    fixed_column: str,
    fixed_value: int,
    x_column: str,
    use_log_y: bool = False,
) -> None:
    plot_df = data_df[data_df[fixed_column] == fixed_value].copy()
    if fixed_column == "fs" and fixed_value == 1 and x_column == "tfs":
        plot_df = plot_df[plot_df["tfs"] <= MAX_TFS_FOR_FS1_PLOT].copy()

    if plot_df.empty:
        print(f"  Skipping {dataset_id} {fixed_column}_{fixed_value}: no data")
        return

    x_values = sorted(plot_df[x_column].unique())
    x_positions = np.arange(len(x_values))
    offsets = np.linspace(
        -BAR_WIDTH / 2,
        BAR_WIDTH / 2,
        len(ENCODER_LABELS),
    )

    fig, ax = plt.subplots(figsize=FIG_SIZE)
    ax_prepass = ax.twinx()

    y_values = []
    prepass_values = []
    prepass_x_positions = x_positions
    encoder_size_values = {}
    for encoder_index, encoder_label in enumerate(ENCODER_LABELS):
        encoder_df = plot_df[plot_df["Encoder"] == encoder_label]
        values = []
        encoder_prepass_values = []
        for x_value in x_values:
            matches = encoder_df[encoder_df[x_column] == x_value]
            if matches.empty:
                values.append(np.nan)
                encoder_prepass_values.append(np.nan)
            else:
                values.append(matches.iloc[0]["csgv_size"])
                encoder_prepass_values.append(matches.iloc[0]["prepass_time"])

        numeric_values = [value for value in values if not pd.isna(value)]
        y_values.extend(numeric_values)
        encoder_size_values[encoder_label] = values

        ax.bar(
            x_positions + offsets[encoder_index],
            values,
            width=BAR_WIDTH,
            color=volcanite_colors[encoder_index],
            edgecolor="black",
            linewidth=0.7,
            zorder=2,
        )

        if SHOW_BAR_VALUE_LABELS:
            for x_position, value in zip(
                x_positions + offsets[encoder_index],
                values,
            ):
                if pd.isna(value):
                    continue

                ax.annotate(
                    BAR_VALUE_FMT.format(value),
                    xy=(x_position, value),
                    xytext=(0, 4),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=8,
                    rotation=90,
                    annotation_clip=False,
                )

        if encoder_label == PREPASS_LINE_ENCODER:
            prepass_values = encoder_prepass_values
            prepass_x_positions = x_positions + offsets[encoder_index]

    prepass_line_values = np.array(prepass_values, dtype=float)
    valid_prepass_mask = ~np.isnan(prepass_line_values)
    if valid_prepass_mask.any():
        ax_prepass.plot(
            prepass_x_positions[valid_prepass_mask],
            prepass_line_values[valid_prepass_mask],
            color=volcanite_colors[2],
            marker="o",
            markersize=4,
            linewidth=1.4,
            zorder=4,
        )
        ax_prepass.set_ylim(
            bottom=0,
            top=np.nanmax(prepass_line_values) * Y_TOP_MARGIN,
        )

        if SHOW_PREPASS_VALUE_LABELS:
            for x_position, value in zip(
                prepass_x_positions[valid_prepass_mask],
                prepass_line_values[valid_prepass_mask],
            ):
                ax_prepass.annotate(
                    PREPASS_VALUE_FMT.format(value),
                    xy=(x_position, value),
                    xytext=(0, 6),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=8,
                    color=volcanite_colors[2],
                    annotation_clip=False,
                )

    dataset_name = replace_name(dataset_id)
    ax.set_xlabel(rf"${x_column}$", fontsize=AXIS_LABEL_SIZE)
    ax.set_ylabel("CSGV Size [GB]", fontsize=AXIS_LABEL_SIZE)
    ax_prepass.set_ylabel("Prepass [s]", fontsize=AXIS_LABEL_SIZE)
    if use_log_y:
        ax.set_yscale("log")

    ax.set_title(
        rf"{latex_text(dataset_name)}, ${fixed_column}={fixed_value}$",
        fontsize=AXIS_LABEL_SIZE,
    )
    ax.set_xticks(x_positions)
    ax.set_xticklabels([str(value) for value in x_values], fontsize=AXIS_TICK_LABEL_SIZE)
    ax.tick_params(axis="y", labelsize=AXIS_TICK_LABEL_SIZE)
    ax_prepass.tick_params(axis="y", labelsize=AXIS_TICK_LABEL_SIZE)
    ax.grid(axis="y", alpha=0.3, zorder=0)

    ax_prepass.set_zorder(ax.get_zorder() + 1)
    ax_prepass.patch.set_visible(False)

    if y_values and not use_log_y:
        y_min = min(y_values)
        y_max = max(y_values)
        if (
            ALLOW_LOWER_VALUE_CUTOFF
            and y_min > 0
            and y_max / y_min <= LOWER_VALUE_CUTOFF_MAX_RATIO
        ):
            y_range = y_max - y_min
            margin = max(y_range * LOWER_VALUE_CUTOFF_MARGIN, y_min * 0.002)
            ax.set_ylim(bottom=max(0, y_min - margin), top=y_max + margin)
        else:
            ax.set_ylim(bottom=0, top=y_max * Y_TOP_MARGIN)

    fig.subplots_adjust(
        top=0.86,
        bottom=0.16,
        left=0.16,
        right=0.84,
    )

    out_path = OUT_DIR / dataset_id / (
        f"comparison-large--fs-tfs-csgv-size"
        f"-{fixed_column}_{fixed_value}"
        f"{'--log' if use_log_y else ''}.pdf"
    )
    save_plot(out_path, fig)
    export_ratio_legend(
        out_path=out_path,
        title=rf"{replace_name(dataset_id)}, {fixed_column}={fixed_value}",
        x_labels=[f"{x_column}{value}" for value in x_values],
        encoder_size_values=encoder_size_values,
        prepass_values=prepass_values,
    )
    plt.close(fig)


def plot_sampling_pair_comparison(
    data_df: pd.DataFrame,
    dataset_id: str,
    pair_comparison: dict,
    use_log_y: bool = False,
) -> None:
    pair_name = pair_comparison["name"]
    pair_values = pair_comparison["values"]
    pair_datasets = pair_comparison.get("datasets")
    if pair_datasets is not None and dataset_id not in pair_datasets:
        return

    plot_df = data_df[
        data_df.apply(
            lambda row: (row["fs"], row["tfs"]) in pair_values,
            axis=1,
        )
    ].copy()
    if plot_df.empty:
        print(f"  Skipping {dataset_id} {pair_name}: no data")
        return

    x_labels = [f"fs{fs} tfs{tfs}" for fs, tfs in pair_values]
    x_positions = np.arange(len(pair_values))
    offsets = np.linspace(
        -BAR_WIDTH / 2,
        BAR_WIDTH / 2,
        len(ENCODER_LABELS),
    )

    fig, ax = plt.subplots(figsize=FIG_SIZE)
    ax_prepass = ax.twinx()

    y_values = []
    prepass_values = []
    prepass_x_positions = x_positions
    encoder_size_values = {}
    for encoder_index, encoder_label in enumerate(ENCODER_LABELS):
        encoder_df = plot_df[plot_df["Encoder"] == encoder_label]
        values = []
        encoder_prepass_values = []
        for fs_value, tfs_value in pair_values:
            matches = encoder_df[
                (encoder_df["fs"] == fs_value)
                & (encoder_df["tfs"] == tfs_value)
            ]
            if matches.empty:
                values.append(np.nan)
                encoder_prepass_values.append(np.nan)
            else:
                values.append(matches.iloc[0]["csgv_size"])
                encoder_prepass_values.append(matches.iloc[0]["prepass_time"])

        numeric_values = [value for value in values if not pd.isna(value)]
        y_values.extend(numeric_values)
        encoder_size_values[encoder_label] = values

        ax.bar(
            x_positions + offsets[encoder_index],
            values,
            width=BAR_WIDTH,
            color=volcanite_colors[encoder_index],
            edgecolor="black",
            linewidth=0.7,
            zorder=2,
        )

        if SHOW_BAR_VALUE_LABELS:
            for x_position, value in zip(
                x_positions + offsets[encoder_index],
                values,
            ):
                if pd.isna(value):
                    continue

                ax.annotate(
                    BAR_VALUE_FMT.format(value),
                    xy=(x_position, value),
                    xytext=(0, 4),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=8,
                    rotation=90,
                    annotation_clip=False,
                )

        if encoder_label == PREPASS_LINE_ENCODER:
            prepass_values = encoder_prepass_values
            prepass_x_positions = x_positions + offsets[encoder_index]

    prepass_line_values = np.array(prepass_values, dtype=float)
    valid_prepass_mask = ~np.isnan(prepass_line_values)
    if valid_prepass_mask.any():
        ax_prepass.plot(
            prepass_x_positions[valid_prepass_mask],
            prepass_line_values[valid_prepass_mask],
            color=volcanite_colors[2],
            marker="o",
            markersize=4,
            linewidth=1.4,
            zorder=4,
        )
        ax_prepass.set_ylim(
            bottom=0,
            top=np.nanmax(prepass_line_values) * Y_TOP_MARGIN,
        )

        if SHOW_PREPASS_VALUE_LABELS:
            for x_position, value in zip(
                prepass_x_positions[valid_prepass_mask],
                prepass_line_values[valid_prepass_mask],
            ):
                ax_prepass.annotate(
                    PREPASS_VALUE_FMT.format(value),
                    xy=(x_position, value),
                    xytext=(0, 6),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=8,
                    color=volcanite_colors[2],
                    annotation_clip=False,
                )

    dataset_name = replace_name(dataset_id)
    ax.set_xlabel("Sampling", fontsize=AXIS_LABEL_SIZE)
    ax.set_ylabel("CSGV Size [GB]", fontsize=AXIS_LABEL_SIZE)
    ax_prepass.set_ylabel("Prepass [s]", fontsize=AXIS_LABEL_SIZE)
    if use_log_y:
        ax.set_yscale("log")

    ax.set_title(
        rf"{latex_text(dataset_name)}",
        fontsize=AXIS_LABEL_SIZE,
    )
    ax.set_xticks(x_positions)
    ax.set_xticklabels(x_labels, fontsize=AXIS_TICK_LABEL_SIZE)
    ax.tick_params(axis="y", labelsize=AXIS_TICK_LABEL_SIZE)
    ax_prepass.tick_params(axis="y", labelsize=AXIS_TICK_LABEL_SIZE)
    ax.grid(axis="y", alpha=0.3, zorder=0)

    ax_prepass.set_zorder(ax.get_zorder() + 1)
    ax_prepass.patch.set_visible(False)

    if y_values and not use_log_y:
        y_min = min(y_values)
        y_max = max(y_values)
        if (
            ALLOW_LOWER_VALUE_CUTOFF
            and y_min > 0
            and y_max / y_min <= LOWER_VALUE_CUTOFF_MAX_RATIO
        ):
            y_range = y_max - y_min
            margin = max(y_range * LOWER_VALUE_CUTOFF_MARGIN, y_min * 0.002)
            ax.set_ylim(bottom=max(0, y_min - margin), top=y_max + margin)
        else:
            ax.set_ylim(bottom=0, top=y_max * Y_TOP_MARGIN)

    fig.subplots_adjust(
        top=0.86,
        bottom=0.16,
        left=0.16,
        right=0.84,
    )

    out_path = OUT_DIR / dataset_id / (
        f"comparison-large--fs-tfs-csgv-size"
        f"-{pair_name}"
        f"{'--log' if use_log_y else ''}.pdf"
    )
    save_plot(out_path, fig)
    export_ratio_legend(
        out_path=out_path,
        title=rf"{replace_name(dataset_id)}, sampling comparison",
        x_labels=x_labels,
        encoder_size_values=encoder_size_values,
        prepass_values=prepass_values,
    )
    plt.close(fig)


def run() -> None:
    export_encoder_legend()
    dataset_dfs = {}

    for file in CSV_DIR.rglob("compression-temporal-eval.csv"):
        dataset_id = file.parent.stem
        if dataset_id not in SELECTED_DATASETS:
            continue

        print(f"  Plotting {dataset_id}")
        data_df = pd.read_csv(file, comment="#", index_col=False)
        data_df.columns = data_df.columns.str.strip()
        plot_df = build_plot_df(data_df)
        dataset_dfs[dataset_id] = plot_df

        plot_sampling_bars(
            plot_df,
            dataset_id=dataset_id,
            fixed_column="fs",
            fixed_value=1,
            x_column="tfs",
            use_log_y=(dataset_id, "fs", 1) in LOG_PLOTS,
        )
        plot_sampling_bars(
            plot_df,
            dataset_id=dataset_id,
            fixed_column="tfs",
            fixed_value=1,
            x_column="fs",
            use_log_y=(dataset_id, "tfs", 1) in LOG_PLOTS,
        )
        for pair_comparison in PAIR_COMPARISONS:
            plot_sampling_pair_comparison(
                plot_df,
                dataset_id=dataset_id,
                pair_comparison=pair_comparison,
                use_log_y=(dataset_id, "pairs", pair_comparison["name"])
                in LOG_PLOTS,
            )

    write_ratio_table(dataset_dfs)
    print(f"  Exported ratio table to {TABLE_OUT_PATH}")


run()
