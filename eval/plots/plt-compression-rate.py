#  Copyright (C) 2026, Max Piochowiak, Karlsruhe Institute of Technology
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
import numpy as np

from matplotlib.offsetbox import AnchoredOffsetbox, HPacker, TextArea, VPacker
from timingplots import plot_timings, plot_timings_grouped
from common import *

import pandas as pd
from pathlib import Path
import matplotlib.pyplot as plt

# CSGV Compression Rates
print("--------------\nPlotting CSGV Compression Rates")
init_plots()

X_SORT_KEY = "Compression Rate [Pcnt]"
LEGEND_ENTRY_COLUMN = "Legend Entry"
LEGEND_BASELINE_COLUMN = "Legend Is Baseline"

# Keep only rows matching these attribute filters.
#
# A scalar selects one exact value:
#     "Encoding Mode": "tmp-Nibble"
#
# A list, tuple, set, or NumPy array accepts any listed value:
#     "Encoding Mode": ["tmp-Nibble", "tmp-Byte"]
#
# Leave the dictionary empty to keep all rows.
INCLUDE_FILTERS = {
    # "Data Set": "spherical",
    "Freq-Sampling": "fs_1",
    "Temp-Freq-Sampling": ["tfs_1"],
    # "Operations": "pxyzls",
}

# Remove rows matching these attribute values after INCLUDE_FILTERS has been
# applied. Leave the dictionary empty to exclude nothing.
EXCLUDE_FILTERS = {
    # "Encoding Mode": "tmp-Nibble",
    # "Keyframe Mode": "NoKF",
}

# Color one selected configuration as a visual baseline. These filters use the
# same scalar/list matching as INCLUDE_FILTERS and EXCLUDE_FILTERS. Leave empty
# to disable the baseline highlight.
BASELINE_CONFIG_FILTERS = {
    "Operations": "pxyzls",
    "Freq-Sampling": "fs_1",
    "Temp-Freq-Sampling": ["tfs_1"],
    "Encoding Mode": "tmp-Nibble",
    # "Keyframe Mode": "NoKF",
}

BASELINE_COLOR = volcanite_colors[2]
BASELINE_EDGE_COLOR = volcanite_colors_dark[2]

# ---------------------------------------------------------------------------
# Dataset legend configuration
# ---------------------------------------------------------------------------

DATASET_LEGEND_ATTRIBUTES = [
    (
        "Freq-Sampling",
        lambda row: [(rf"$f_s=\mathrm{{{latex_text(row['Freq-Sampling'])}}}$", None)],
    ),
    (
        "Temp-Freq-Sampling",
        lambda row: [(rf"$t_f=\mathrm{{{latex_text(row['Temp-Freq-Sampling'])}}}$", None)],
    ),
    ("Operations", lambda row: highlight_operations(row["Operations"])),
    ("Encoding Mode", lambda row: [(latex_text(get_legend_attribute_value(row, "Encoding Mode")), None)]),
    ("Keyframe Mode", lambda row: [(latex_text(get_legend_attribute_value(row, "Keyframe Mode")), None)]),
]

USE_COMBINED_DATASET_LEGEND = True
ADD_DATASET_LEGEND_TO_PLOTS = not USE_COMBINED_DATASET_LEGEND
COMBINED_DATASET_LEGEND_PATH = Path("../results/plots/csgv-compression-legend.pdf")
DATASET_LEGEND_COLUMNS = 2


def latex_text(value) -> str:
    """
    Escape values that should appear as normal LaTeX text.
    """
    return str(value).replace("_", r"\_")


def highlight_operations(value) -> list:
    """
    Highlight the operation suffix after the first 't' in the dataset legend.
    """
    return operation_label_segments(
        value,
        color_after_first_t=True,
        text_formatter=latex_text,
    )


def get_legend_attribute_value(row: pd.Series, column: str):
    if column == "Keyframe Mode" and row["Encoding Mode"] == "tmp-Nibble":
        return ""

    if pd.isna(row[column]):
        return None

    return format_attribute_value(column, row[column])


def get_varying_legend_attributes(data_df: pd.DataFrame) -> list:
    """Return legend attributes that differ between filtered configurations."""
    varying_attributes = []

    for column, formatter in DATASET_LEGEND_ATTRIBUTES:
        if column not in data_df.columns:
            raise KeyError(
                f"Legend column '{column}' does not exist. "
                f"Available columns: {list(data_df.columns)}"
            )

        values = data_df.apply(
            lambda row: get_legend_attribute_value(row, column),
            axis=1,
        )

        if values.nunique(dropna=False) > 1:
            varying_attributes.append((column, formatter))

    return varying_attributes


def make_text_area(text: str, color=None, fontsize=None) -> TextArea:
    textprops = {}
    if color is not None:
        textprops["color"] = color
    if fontsize is not None:
        textprops["size"] = fontsize

    return TextArea(text, textprops=textprops)


def make_segment_box(segments: list, fontsize=None) -> HPacker:
    return HPacker(
        children=[
            make_text_area(text, color=color, fontsize=fontsize)
            for text, color in segments
        ],
        align="baseline",
        pad=0,
        sep=0,
    )


def build_aligned_legend_grid(
        data_df: pd.DataFrame,
        attributes: list,
        fontsize=None,
) -> HPacker:
    """Build the legend body as columns so attributes align across rows."""
    label_column = VPacker(
        children=[
            make_text_area(
                f"{row[LEGEND_ENTRY_COLUMN]}:",
                color=BASELINE_COLOR if row.get(LEGEND_BASELINE_COLUMN, False) else None,
                fontsize=fontsize,
            )
            for _, row in data_df.iterrows()
        ],
        align="right",
        pad=0,
        sep=2,
    )
    columns = [label_column]

    for attribute_index, (_, formatter) in enumerate(attributes):
        is_last_attribute = attribute_index == len(attributes) - 1
        attribute_cells = []

        for _, row in data_df.iterrows():
            segments = list(formatter(row))
            if not is_last_attribute:
                segments.append((",", None))
            attribute_cells.append(make_segment_box(segments, fontsize=fontsize))

        columns.append(
            VPacker(
                children=attribute_cells,
                align="left",
                pad=0,
                sep=2,
            )
        )

    return HPacker(children=columns, align="baseline", pad=0, sep=8)


def split_dataframe_into_columns(data_df: pd.DataFrame, column_count: int) -> list[pd.DataFrame]:
    column_count = max(1, column_count)
    rows_per_column = int(np.ceil(len(data_df) / column_count))

    return [
        data_df.iloc[start:start + rows_per_column]
        for start in range(0, len(data_df), rows_per_column)
    ]


def build_legend_columns(
        data_df: pd.DataFrame,
        attributes: list,
        column_count: int,
        fontsize=None,
) -> HPacker:
    column_boxes = [
        build_aligned_legend_grid(column_df, attributes, fontsize=fontsize)
        for column_df in split_dataframe_into_columns(data_df, column_count)
        if not column_df.empty
    ]

    return HPacker(children=column_boxes, align="baseline", pad=0, sep=24)


def build_dataset_legend_box(
        data_df: pd.DataFrame,
        title: str = "Configurations",
        attributes=None,
        column_count: int = DATASET_LEGEND_COLUMNS,
        fontsize=None,
        title_fontsize=None,
) -> VPacker:
    legend_attributes = get_varying_legend_attributes(data_df) if attributes is None else attributes
    legend_parts = [
        make_text_area(title, fontsize=title_fontsize),
        build_legend_columns(
            data_df,
            legend_attributes,
            column_count,
            fontsize=fontsize,
        ),
    ]

    return VPacker(children=legend_parts, align="left", pad=0, sep=3)


def add_dataset_legend(
        ax,
        data_df: pd.DataFrame,
        title: str = "Configurations",
        attributes=None,
        column_count: int = DATASET_LEGEND_COLUMNS,
        loc: str = "upper left",
        bbox_to_anchor=(1.01, 1.0),
        fontsize=None,
        title_fontsize=None,
):
    """Add a legend that explains the plotted configuration ids."""
    # Preserve an already existing legend, e.g. ["Original", "CSGV"]
    main_legend = ax.get_legend()
    if main_legend is not None:
        ax.add_artist(main_legend)

    dataset_legend = AnchoredOffsetbox(
        loc=loc,
        child=build_dataset_legend_box(
            data_df,
            title=title,
            attributes=attributes,
            column_count=column_count,
            fontsize=fontsize,
            title_fontsize=title_fontsize,
        ),
        bbox_to_anchor=bbox_to_anchor,
        bbox_transform=ax.transAxes,
        borderpad=0,
        frameon=False,
    )
    ax.add_artist(dataset_legend)

    return dataset_legend


def save_dataset_legend(
        data_df: pd.DataFrame,
        path: Path,
        title: str = "Configurations",
        attributes=None,
        column_count: int = DATASET_LEGEND_COLUMNS,
) -> None:
    row_count = max(1, len(data_df))
    rows_per_column = int(np.ceil(row_count / max(1, column_count)))
    fig, ax = plt.subplots(figsize=(12, 0.28 * rows_per_column + 0.5))
    ax.axis("off")

    legend = AnchoredOffsetbox(
        loc="upper left",
        child=build_dataset_legend_box(
            data_df,
            title=title,
            attributes=attributes,
            column_count=column_count,
        ),
        bbox_to_anchor=(0.0, 1.0),
        bbox_transform=ax.transAxes,
        borderpad=0,
        frameon=False,
    )
    ax.add_artist(legend)

    path.parent.mkdir(parents=True, exist_ok=True)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    legend_bbox = legend.get_window_extent(renderer).expanded(1.02, 1.08)
    fig.savefig(
        path,
        format="pdf",
        dpi=1200,
        bbox_inches=legend_bbox.transformed(fig.dpi_scale_trans.inverted()),
    )
    plt.close(fig)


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


def config_mask(data_df: pd.DataFrame, config_filters: dict) -> pd.Series:
    mask = pd.Series(True, index=data_df.index)

    for column, expected in config_filters.items():
        if column not in data_df.columns:
            raise KeyError(
                f"Baseline-config column '{column}' does not exist. "
                f"Available columns: {list(data_df.columns)}"
            )

        mask &= value_mask(data_df[column], expected)

    return mask


def get_baseline_mask(data_df: pd.DataFrame) -> pd.Series:
    if not BASELINE_CONFIG_FILTERS:
        return pd.Series(False, index=data_df.index)

    return config_mask(data_df, BASELINE_CONFIG_FILTERS)


def is_baseline_config(row: pd.Series) -> bool:
    if not BASELINE_CONFIG_FILTERS:
        return False

    for column, expected in BASELINE_CONFIG_FILTERS.items():
        if column not in row.index:
            raise KeyError(
                f"Baseline-config column '{column}' does not exist. "
                f"Available columns: {list(row.index)}"
            )

        if not bool(value_mask(pd.Series([row[column]]), expected).iloc[0]):
            return False

    return True


def color_baseline_bars(ax, x, baseline_mask: pd.Series) -> None:
    if not baseline_mask.any():
        return

    x_positions = np.asarray(x)
    baseline_values = baseline_mask.to_numpy()

    for bar in ax.patches:
        bar_center = bar.get_x() + bar.get_width() / 2
        nearest_index = int(np.argmin(np.abs(x_positions - bar_center)))

        if baseline_values[nearest_index]:
            bar.set_facecolor(BASELINE_COLOR)
            bar.set_edgecolor(BASELINE_EDGE_COLOR)


def load_filtered_data(file: Path) -> tuple[pd.DataFrame, int]:
    data_df = pd.read_csv(file, comment="#")
    data_df.columns = data_df.columns.str.strip()
    data_df["Voxels"] = data_df["DimX"] * data_df["DimY"] * data_df["DimZ"]
    data_df["Labels/Voxels"] = data_df["Labels"] / data_df["Voxels"]

    unfiltered_row_count = len(data_df)
    data_df = apply_filters(data_df, INCLUDE_FILTERS, EXCLUDE_FILTERS)

    if data_df.empty:
        return data_df, unfiltered_row_count

    return data_df.sort_values(by=X_SORT_KEY), unfiltered_row_count


def legend_entry_key(row: pd.Series, attributes: list) -> tuple:
    return tuple(
        get_legend_attribute_value(row, column)
        for column, _ in attributes
    )


def assign_legend_entries(
        data_frames: list[pd.DataFrame],
        attributes: list,
) -> pd.DataFrame:
    entry_index = 1
    entry_ids = {}
    legend_rows_by_key = {}
    legend_rows = []

    for data_df in data_frames:
        entries = []
        for _, row in data_df.iterrows():
            key = legend_entry_key(row, attributes)

            if key not in entry_ids:
                entry_ids[key] = str(entry_index)
                legend_row = row.copy()
                legend_row[LEGEND_ENTRY_COLUMN] = entry_ids[key]
                legend_row[LEGEND_BASELINE_COLUMN] = is_baseline_config(row)
                legend_rows_by_key[key] = legend_row
                legend_rows.append(legend_row)
                entry_index += 1
            elif is_baseline_config(row):
                legend_rows_by_key[key][LEGEND_BASELINE_COLUMN] = True

            entries.append(entry_ids[key])
        data_df[LEGEND_ENTRY_COLUMN] = entries

    if not legend_rows:
        return pd.DataFrame()

    return pd.DataFrame(legend_rows)


base_compression_csv = Path("../results/compression-temporal-eval/")
plot_data = []

for file in sorted(base_compression_csv.rglob('*.csv')):
    if "RatioKF" in file.stem:
        continue
    data_df, unfiltered_row_count = load_filtered_data(file)

    if data_df.empty:
        print(f"  Skipping {file}: no rows remain after filtering.")
        continue

    plot_data.append((file, data_df, unfiltered_row_count))

combined_data_df = pd.concat(
    [data_df for _, data_df, _ in plot_data],
    ignore_index=True,
) if plot_data else pd.DataFrame()
combined_legend_attributes = (
    get_varying_legend_attributes(combined_data_df)
    if not combined_data_df.empty
    else []
)
combined_legend_df = assign_legend_entries(
    [data_df for _, data_df, _ in plot_data],
    combined_legend_attributes,
)

if USE_COMBINED_DATASET_LEGEND and plot_data:
    print(f"  Plotting combined compression legend")
    save_dataset_legend(
        combined_legend_df,
        COMBINED_DATASET_LEGEND_PATH,
        attributes=combined_legend_attributes,
    )

for file, data_df, unfiltered_row_count in plot_data:
    x = np.arange(len(data_df))
    entry_labels = data_df[LEGEND_ENTRY_COLUMN].tolist()
    baseline_mask = get_baseline_mask(data_df)

    print(
        f"  Plotting compression rates {file.stem} "
        f"({len(data_df)} of {unfiltered_row_count} row(s))"
    )

    fig, ax = plt.subplots(figsize=(10, 2.5))
    plot_timings(x, data_df["Compression Rate [Pcnt]"],
                 xticklabels=entry_labels, color=volcanite_colors[0],
                 barwidth=0.6, ylabel=r"Compression Rate [\%]",
                 fig=fig, ax=ax)
    color_baseline_bars(ax, x, baseline_mask)

    if ADD_DATASET_LEGEND_TO_PLOTS:
        add_dataset_legend(ax, data_df, attributes=combined_legend_attributes)

    save_plot(f"../results/plots/{file.parent.stem}/csgv-compression-rates.pdf", fig)
    plt.close(fig)

    for l in ["linear", "log"]:
        print(f"  Plotting orig. and csgv sizes {l}")

        fig, ax = plt.subplots(figsize=(10, 2.5))
        plot_timings_grouped(x, [data_df["Orig Size [GB]"],
                                 data_df["CSGV Size [GB]"]],
                             ylabel="Size [GB]", xticklabels=entry_labels,
                             labels=["Original", "CSGV"], marknan=False, barwidth=0.5, baroffsetscale=0.4, fig=fig,
                             ax=ax)
        ax.set_yscale(l)
        color_baseline_bars(ax, x, baseline_mask)

        if ADD_DATASET_LEGEND_TO_PLOTS:
            add_dataset_legend(ax, data_df, attributes=combined_legend_attributes)

        save_plot(f"../results/plots/{file.parent.stem}/csgv-compression-sizes_{l}.pdf", fig)
        plt.close(fig)
