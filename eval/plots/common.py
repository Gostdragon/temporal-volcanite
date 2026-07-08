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

import pathlib
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import rc, colormaps
from matplotlib.colors import ListedColormap


# create Volcanite colormap and register with matplotlib
volcanite_colors = [
    (128/255, 177/255, 211/255),  # volcanitecol5: light blue #80B1D3
    (255/255, 255/255, 179/255),  # volcanitecol2: light yellow #FFFFB3
    (251/255, 128/255, 114/255),  # volcanitecol4: light red #FB8072
    (179/255, 222/255, 105/255),  # volcanitecol7: light green #B3DE69
    (190/255, 186/255, 218/255),  # volcanitecol3: light purple #BEBADA
    (141/255, 211/255, 199/255),  # volcanitecol1: light teal #8DD3C7
    (253/255, 180/255,  98/255),  # volcanitecol6: orange #FDB462
]

volcanite_temporal_colors = [
    (245/255, 133/255, 24/255), # bright orange #f58518
    (76/255, 120/255, 168/255), # bright blue #4c78a8
]

volcanite_colors_dark = [(r * 0.6, g * 0.6, b * 0.6) for (r,g,b) in volcanite_colors]
volcanite_cmap = ListedColormap(volcanite_colors)
colormaps.register(volcanite_cmap, name='volcanite_cmap')

OPERATION_REPLACEMENTS = [
    ("txtytz", "tn"),
    ("tdxtdytdz", "td"),
    ("tltntstd", "t"),
    ("xyz", "n"),
    ("pnls", "o"),
]

ENCODER_REPLACEMENTS = [
    ("tmp-Nibble", "tmp_nibble"),
    ("tmp-Byte-trANS", "tmp_byte_trANS"),
    ("tmp-Byte", "tmp_byte"),
    ("EquidistantKF", "EQ_KF"),
    ("NoKF", "No_KF"),
]

# setup default plot configurations
def init_plots():
    plt.rcParams["text.usetex"] = True
    plt.rcParams["text.latex.preamble"] = r"\usepackage{amsmath}\usepackage{amssymb}"
    plt.rcParams["font.family"] = "serif"
    plt.rcParams["font.serif"] = "Computer Modern Roman"
    plt.rcParams["font.size"] = 14
    #rc('axes', prop_cycle=(cycler(color=volcanite_colors, edgecolor=volcanite_colors_dark)))
    # rc("image", cmap="volcanite_cmap")


# data set names and labels
data_set_ids = [
    # "Ara2016", "azba", "cells", "fiber", "Griesser2022-sample", "Griesser2022-validation",
    #             "H01-bloodvessel", "H01-wm", "liconn", "Motta2019-small", "Motta2019", "pa66", "Wolny2020",
    #             "xtm-battery",
    "spherical", "spherical_large", "spherical_newpheno", "tumor"]
shading_mode_ids = ["local", "shadow", "ao", "pt"]

def get_data_set_tex(dataset : str):
    _dataset2tex = {"pa66": "\\textsc{Polyamid}",
                    "Ara2016": "\\textsc{MouseBA}",
                    "Griesser2022-sample": "\\textsc{Fabric}",
                    "Griesser2022-validation": "\\textsc{Fabric$_{\\textsc{val}}$}",
                    "Wolny2020": "\\textsc{Plant}",
                    "xtm-battery": "\\textsc{Battery}",
                    "azba": "\\textsc{AZBA}",
                    "H01-bloodvessel": "\\textsc{H01$_{\\textsc{BV}}$}",
                    "H01-wm": "\\textsc{H01$_{\\textsc{WM}}$}",
                    "liconn": "\\textsc{Liconn}",
                    "Motta2019-small": "\\textsc{MouseL4$_\\textsc{S}$}",
                    "Motta2019": "\\textsc{MouseL4}",
                    "cells": "\\textsc{Cells}",
                    "fiber": "\\textsc{Fiber}",
                    "celegans": "\\textsc{CElegans}",
                    "synth20b": "\\textsc{Synth}",
                    "synth20": "\\textsc{Synth}",
                    "spherical": "\\textsc{Spherical}",
                    "spherical_large": "\\textsc{Spherical_large}",
                    "spherical_newpheno": "\\textsc{Spherical_newpheno}",
                    "tumor": "\\textsc{Tumor}",
                    }
    return _dataset2tex[dataset]


def format_operation_label(value) -> str:
    """Apply compact operation-label replacements."""
    label = str(value)

    for old, new in OPERATION_REPLACEMENTS:
        label = label.replace(old, new)

    return label


def format_encoder_label(value) -> str:
    """Apply compact encoder-label replacements."""
    label = str(value)

    for old, new in ENCODER_REPLACEMENTS:
        label = label.replace(old, new)

    return label


def format_plot_name(value) -> str:
    """Apply shared naming rules for visible plot titles/names."""
    return format_encoder_label(format_operation_label(value))


def format_attribute_value(column: str, value) -> str:
    """Return a display label for values with shared plot naming rules."""
    if column == "Operations":
        return format_operation_label(value)

    if column in ("Encoding Mode", "Keyframe Mode"):
        return format_encoder_label(value)

    return str(value)


def operation_label_segments(
    value,
    color_after_first_t: bool = False,
    text_formatter=str,
) -> list:
    """
    Return compact operation-label text segments.

    By default, the complete operation label is colored red. With
    color_after_first_t enabled, the suffix starting at the first "t" is
    colored green.
    """
    label = format_operation_label(value)
    first_t_index = label.find("t")

    if not color_after_first_t or first_t_index == -1:
        return [(text_formatter(label), volcanite_colors[2])]

    return [
        (text_formatter(label[:first_t_index]), volcanite_colors[2]),
        (text_formatter(label[first_t_index:]), volcanite_colors[3]),
    ]

def save_plot(file : pathlib.Path | str, fig : plt.Figure):
    # plt.tight_layout()

    if type(file) == str:
        file = pathlib.Path(file)
    file.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(file, format="pdf", dpi=1200, bbox_inches="tight")


######### tables

def df_to_latex_rows(df : pd.DataFrame, column_fmts = None):
    rows = []
    for _, row in df.iterrows():
        if column_fmts:
            row_str = ' & '.join(fmt.format(val) for fmt, val in zip(column_fmts, row.values)) + ' \\\\'
        else:
            row_str = ' & '.join(str(val) for val in row.values) + ' \\\\'
        rows.append(row_str)

    latex_rows_only = '\n'.join(rows) + "\n"
    return latex_rows_only
