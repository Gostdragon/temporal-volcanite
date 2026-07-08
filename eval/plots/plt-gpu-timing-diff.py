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

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common import format_plot_name, volcanite_colors, volcanite_colors_dark


DEFAULT_STAGES = ["Total"]
COMPONENT_STAGES = ["Cache", "Decompress", "Render", "Post-Process", "Other"]
REQUIRED_COLUMNS = ["Total", "Cache", "Decompress", "Render", "Post-Process"]
REPO_ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create a frame timing diff image for two Volcanite timing CSV "
            "configurations. Delta is computed as B - A."
        )
    )
    parser.add_argument("config_a", type=Path, help="Baseline *_timing.csv file.")
    parser.add_argument("config_b", type=Path, help="Comparison *_timing.csv file.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Output image path. Defaults to results/plots/frame_timing_diffs/<a>__vs__<b>.png.",
    )
    parser.add_argument("--label-a", default=None, help="Label for the baseline configuration.")
    parser.add_argument("--label-b", default=None, help="Label for the comparison configuration.")
    parser.add_argument(
        "--stages",
        nargs="+",
        default=DEFAULT_STAGES,
        help=(
            "Columns to diff. Use 'components' for Cache/Decompress/Render/"
            "Post-Process/Other. Default: Total."
        ),
    )
    parser.add_argument(
        "--relative",
        action="store_true",
        help="Plot relative difference in percent instead of milliseconds.",
    )
    parser.add_argument(
        "--start-frame",
        type=int,
        default=0,
        help="First frame index to include.",
    )
    parser.add_argument(
        "--end-frame",
        type=int,
        default=None,
        help="Last frame index to include, inclusive.",
    )
    parser.add_argument(
        "--truncate",
        action="store_true",
        help="Compare up to the shorter file length when frame counts differ.",
    )
    parser.add_argument(
        "--title",
        default=None,
        help="Optional plot title.",
    )
    return parser.parse_args()


def default_output_path(config_a: Path, config_b: Path) -> Path:
    name_a = config_a.stem.removesuffix("_timing")
    name_b = config_b.stem.removesuffix("_timing")
    return REPO_ROOT / "results" / "plots" / "frame_timing_diffs" / f"{name_a}__vs__{name_b}.png"


def read_timing_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(path)

    df = pd.read_csv(path, comment="#")
    missing = [column for column in REQUIRED_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(f"{path} is missing timing column(s): {', '.join(missing)}")

    if "Other" not in df.columns:
        df["Other"] = df["Total"] - df["Cache"] - df["Decompress"] - df["Render"] - df["Post-Process"]

    return df


def normalize_stages(stages: list[str]) -> list[str]:
    normalized: list[str] = []
    for stage in stages:
        if stage.lower() == "components":
            normalized.extend(COMPONENT_STAGES)
        else:
            normalized.append(stage)

    result = []
    for stage in normalized:
        if stage not in result:
            result.append(stage)
    return result


def aligned_frame_slice(
    df_a: pd.DataFrame,
    df_b: pd.DataFrame,
    start_frame: int,
    end_frame: int | None,
    truncate: bool,
) -> tuple[pd.DataFrame, pd.DataFrame, np.ndarray]:
    if len(df_a) != len(df_b) and not truncate:
        raise ValueError(
            f"Frame counts differ ({len(df_a)} vs {len(df_b)}). "
            "Pass --truncate to compare the shared prefix."
        )

    frame_count = min(len(df_a), len(df_b))
    if end_frame is None:
        end_frame = frame_count - 1

    if start_frame < 0 or end_frame < start_frame:
        raise ValueError("Invalid frame range.")

    if end_frame >= frame_count:
        raise ValueError(
            f"Frame range ends at {end_frame}, but only {frame_count} aligned frame(s) are available."
        )

    frame_indices = np.arange(start_frame, end_frame + 1)
    return (
        df_a.iloc[start_frame : end_frame + 1].reset_index(drop=True),
        df_b.iloc[start_frame : end_frame + 1].reset_index(drop=True),
        frame_indices,
    )


def compute_delta(df_a: pd.DataFrame, df_b: pd.DataFrame, stage: str, relative: bool) -> np.ndarray:
    baseline = df_a[stage].to_numpy(dtype=float)
    delta = df_b[stage].to_numpy(dtype=float) - baseline

    if relative:
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(baseline != 0.0, delta / baseline * 100.0, np.nan)

    return delta


def plot_diff(
    df_a: pd.DataFrame,
    df_b: pd.DataFrame,
    frame_indices: np.ndarray,
    stages: list[str],
    label_a: str,
    label_b: str,
    relative: bool,
    title: str | None,
) -> tuple[plt.Figure, plt.Axes]:
    fig_height = 4.8 if len(stages) == 1 else 5.8
    fig, axes = plt.subplots(
        2,
        1,
        sharex=True,
        constrained_layout=True,
        figsize=(10.0, fig_height),
        gridspec_kw={"height_ratios": [1.0, 1.25]},
    )
    timing_ax, diff_ax = axes

    timing_ax.plot(frame_indices, df_a["Total"], color=volcanite_colors_dark[0], linewidth=1.2, label=label_a)
    timing_ax.plot(frame_indices, df_b["Total"], color=volcanite_colors_dark[2], linewidth=1.2, label=label_b)
    timing_ax.set_ylabel("Frame time [ms]")
    timing_ax.grid(axis="y", color="gray", alpha=0.4, linewidth=0.5)
    timing_ax.legend(loc="upper right")

    total_delta = compute_delta(df_a, df_b, "Total", relative)
    bar_colors = np.where(total_delta >= 0.0, "#fb8072", "#8dd3c7")
    diff_ax.bar(frame_indices, total_delta, width=0.8, color=bar_colors, edgecolor="#333333", linewidth=0.3, label="Total")

    if stages != ["Total"]:
        for i, stage in enumerate(stages):
            if stage == "Total":
                continue
            delta = compute_delta(df_a, df_b, stage, relative)
            color_idx = (i + 1) % len(volcanite_colors)
            diff_ax.plot(
                frame_indices,
                delta,
                linewidth=1.0,
                color=volcanite_colors_dark[color_idx],
                label=stage,
            )

    diff_ax.axhline(0.0, color="#222222", linewidth=0.8)
    diff_ax.set_xlabel("Video frame")
    diff_ax.set_ylabel("Delta [%]" if relative else "Delta [ms]")
    diff_ax.grid(axis="y", color="gray", alpha=0.4, linewidth=0.5)
    if stages != ["Total"]:
        diff_ax.legend(loc="upper right", ncols=min(3, len(stages)))

    if title:
        fig.suptitle(title)

    return fig, diff_ax


def main() -> None:
    args = parse_args()

    stages = normalize_stages(args.stages)
    df_a = read_timing_csv(args.config_a)
    df_b = read_timing_csv(args.config_b)

    missing = [stage for stage in stages if stage not in df_a.columns or stage not in df_b.columns]
    if missing:
        raise ValueError(f"Requested stage(s) not present in both CSV files: {', '.join(missing)}")

    df_a, df_b, frame_indices = aligned_frame_slice(
        df_a,
        df_b,
        args.start_frame,
        args.end_frame,
        args.truncate,
    )

    label_a = args.label_a or format_plot_name(args.config_a.stem.removesuffix("_timing"))
    label_b = args.label_b or format_plot_name(args.config_b.stem.removesuffix("_timing"))
    output_path = args.output or default_output_path(args.config_a, args.config_b)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    fig, _ = plot_diff(
        df_a=df_a,
        df_b=df_b,
        frame_indices=frame_indices,
        stages=stages,
        label_a=label_a,
        label_b=label_b,
        relative=args.relative,
        title=args.title,
    )
    fig.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close(fig)

    print(f"Saved frame timing diff image: {output_path}")


if __name__ == "__main__":
    main()
