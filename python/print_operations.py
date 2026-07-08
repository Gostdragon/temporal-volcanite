

import sys
import os
import re
import glob
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
import matplotlib

matplotlib.use("Agg")  # non-interactive backend – safe for threads
import matplotlib.pyplot as plt
import numpy as np

from operations_const import operations_string, make_cmap, MAX_THREADS
from volcanite.converter import read_hdf5


# ── 2. File discovery & grouping ──────────────────────────────────────────────
RE_LOD = re.compile(r"_currentFrame(\d{4})_lod_(\d{2})\.hdf5$", re.IGNORECASE)

SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
DATA_DIR = os.path.join(SCRIPT_DIR, "data")


@dataclass
class FrameGroup:
    frame_id: int
    lod_files: dict[int, str] = field(default_factory=dict)  # lod_id → path

    @property
    def label(self) -> str:
        return f"f{self.frame_id:03d}"

    def sorted_lods(self) -> list[tuple[int, str]]:
        """[(lod_id, path), …] in ascending LOD order."""
        return sorted(self.lod_files.items())


def find_and_group(args: list[str]) -> list[list["FrameGroup"]]:
    candidates = []
    for path in args:
        if os.path.isdir(path):
            candidates.append(glob.glob(os.path.join(path, "*.hdf5")))
        else:
            candidates.append([path])

    groups: list[dict[int, FrameGroup]] = []
    g: dict[int, FrameGroup] = {}
    c = 0
    for dataset in candidates:
        group: dict[int, FrameGroup] = {}
        for path in dataset:
            m = RE_LOD.search(os.path.basename(path))
            if m:
                fid = int(m.group(1))
                lid = int(m.group(2))
                grp = group.setdefault(fid, FrameGroup(frame_id=fid))
                grp.lod_files[lid] = path
                c += 1

        groups.append(group)

    groups_out = []
    for grp in groups:
        groups_out.append(sorted(grp.values(), key=lambda g: g.frame_id))

    return groups_out

def parse_file(path: str) -> dict[str, int]:
    """
    Read an HDF5 file containing already-counted operation frequencies.

    The input array stores counts directly: entry i is the count for
    operations_string[i].

    Supported input sizes:
    - smaller than len(operations_string): map only the available entries and
      ignore operation strings without a corresponding count.
    - exactly len(operations_string): direct one-to-one mapping.
    - any integer multiple of len(operations_string), e.g. 2x or 4x: split the
      input into equally sized blocks and add the blocks element-wise.
    """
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

    if n_input < n_ops:
        # The file contains fewer counters than there are operation names.
        # Only map the available counters.
        folded_counts = op_counts

    elif n_input == n_ops:
        # Exact one-to-one mapping.
        folded_counts = op_counts

    elif n_input % n_ops == 0:
        # The file contains repeated operation-count blocks.
        # Examples:
        #   2x: [block0 | block1] -> block0 + block1
        #   4x: [block0 | block1 | block2 | block3] -> sum of all blocks
        folded_counts = op_counts.reshape(-1, n_ops).sum(axis=0)

    else:
        raise ValueError(
            f"Unsupported operation-count array size in {path}: "
            f"got {n_input}, expected <= {n_ops} or a multiple of {n_ops}."
        )

    counts: dict[str, int] = {}
    for i, c in enumerate(folded_counts):
        if c:
            counts[operations_string[i]] = int(c)

    return counts


# ── 4. Chart helpers ──────────────────────────────────────────────────────────
def sorted_ops(count_dicts: list[dict[str, int]]) -> list[str]:
    """All op names present in count_dicts, sorted by total count descending."""
    totals: dict[str, int] = defaultdict(int)
    for d in count_dicts:
        if not d:
            continue
        for op, n in d.items():
            totals[op] += n
    return sorted(totals, key=totals.__getitem__, reverse=True)
    # return [x.__getitem__() for x in totals]# totals, key=totals.__getitem__, reverse=True)


def save_stacked_bar(
        *,
        all_ops: list[str],
        series: list[tuple[str, dict[str, int]]],  # [(label, counts), …]
        colours: list,
        title: str,
        out_path: str,
        legend_title: str = "Series",
) -> None:
    """Draw and save a stacked bar chart.  Thread-safe (uses object-level API)."""
    n_ops = len(all_ops)
    x = np.arange(n_ops)

    # Compute grand total across all series and ops for percentage normalization
    grand_total = sum(
        c for _, counts in series if counts for c in counts.values()
    )

    fig, ax = plt.subplots(figsize=(max(12, n_ops * 0.8), 7))
    bottoms = np.zeros(n_ops)

    for (label, counts), colour in zip(series, colours):
        counts = counts or {}
        heights = np.array([counts.get(op, 0) for op in all_ops], dtype=float)
        heights_pct = heights / grand_total * 100.0 if grand_total > 0 else heights
        ax.bar(x, heights_pct, bottom=bottoms, color=colour,
               label=label, edgecolor="white", linewidth=0.3)
        bottoms += heights_pct

    ax.set_xticks(x)
    ax.set_xticklabels(all_ops, rotation=45, ha="right", fontsize=9)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.1f}%"))
    ax.set_ylabel("Operation count")
    ax.set_xlabel("Operation")
    ax.set_title(title)

    ncol = max(1, len(series) // 25)
    ax.legend(title=legend_title, bbox_to_anchor=(1.01, 1), loc="upper left",
              borderaxespad=0, ncol=ncol, fontsize=7)

    fig.tight_layout()
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


# ── 5. Per-frame worker ───────────────────────────────────────────────────────
def process_frame(grp: FrameGroup, out_dir: str) -> tuple[int, dict[str, int]]:
    """
    Parse all LOD files for one frame, save per-frame chart, and return
    (frame_id, combined_counts) for the global chart.
    """
    lod_pairs = grp.sorted_lods()  # [(lod_id, path), …]

    lod_counts: list[dict[str, int]] = []
    series: list[tuple[str, dict[str, int]]] = []

    for lid, path in lod_pairs:
        counts = parse_file(path)
        if counts is None:
            raise RuntimeError(f"parse_file returned None for {path}")
        lod_counts.append(counts)
        series.append((f"lod_{lid:02d}", counts))

    lod_ids = [lid for lid, _ in lod_pairs]
    lod_colours, _, _ = make_cmap(lod_ids)
    all_ops = sorted_ops(lod_counts)

    out_path = os.path.join(out_dir, f"{grp.label}_operations.png")
    save_stacked_bar(
        all_ops=all_ops,
        series=series,
        colours=lod_colours,
        title=f"Operation distribution – {grp.label} (per LOD)",
        out_path=out_path,
        legend_title="LOD level",
    )
    print(f"  [frame {grp.label}] saved → {out_path}")

    # Combine all LODs for the global chart
    combined: dict[str, int] = defaultdict(int)
    for d in lod_counts:
        if not d:
            continue
        for op, n in d.items():
            combined[op] += n

    return grp.frame_id, dict(combined)


# ── 6. Global chart ───────────────────────────────────────────────────────────
def save_global_chart(
        groups: list[FrameGroup],
        frame_counts: dict[int, dict[str, int]],
        out_dir: str, ) -> None:
    series = [(grp.label, frame_counts[grp.frame_id]) for grp in groups if grp.frame_id in frame_counts]
    if not series:
        print("\n  [total]  skipped: no frame counts available", file=sys.stderr)
        return
    frame_ids = [grp.frame_id for grp in groups if grp.frame_id in frame_counts]
    frame_colours, _, _ = make_cmap(frame_ids)
    all_ops = sorted_ops([c for _, c in series])
    out_path = os.path.join(out_dir, "total_operations.png")

    save_stacked_bar(
        all_ops=all_ops,
        series=series,
        colours=frame_colours,
        title="Operation distribution – all frames combined (LODs summed per frame)",
        out_path=out_path,
        legend_title="Frame",
    )
    print(f"\n  [total]  saved → {out_path}")


# ── 7. Main ───────────────────────────────────────────────────────────────────
def main() -> None:
    args = sys.argv[1:]

    input_data_paths = []
    output_data_paths = []
    for dir_name in args:
        if os.path.isabs(dir_name):
            input_data_paths.append(os.path.join(dir_name, "operations"))
            output_data_paths.append(os.path.join(dir_name, "visualizations"))

        else:
            input_data_paths.append(os.path.join(DATA_DIR, dir_name, "operations"))
            output_data_paths.append(os.path.join(DATA_DIR, dir_name, "visualizations"))

    groups = find_and_group(input_data_paths)
    if not groups:
        print("No matching *_f<NNNN>_lod_<LL>.hdf5 files found.", file=sys.stderr)
        print("Usage: python visualize_operations.py [dir | file1 file2 ...]",
              file=sys.stderr)
        sys.exit(1)

    for out_path in output_data_paths:
        os.makedirs(out_path, exist_ok=True)

    total_lods = sum(len(g.lod_files) for dataset in groups for g in dataset)
    total_frames = sum(len(g) for g in groups)
    print(f"Found {len(groups)} datasets with {total_frames} frame group(s) total, {total_lods} LOD file(s) total.\n"
          f"Processing with {min(len(groups), MAX_THREADS)} worker thread(s)…\n")

    frame_counts: list[dict[int, dict[str, int]]] = []

    max_workers = min(len(groups), MAX_THREADS)

    c = 0
    for dataset in groups:
        frame_count: dict[int, dict[str, int]] = {}
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(process_frame, grp, output_data_paths[c]): grp for grp in dataset}
            for fut in as_completed(futures):
                grp = futures[fut]
                try:
                    fid, combined = fut.result()
                    frame_count[fid] = combined
                except Exception as exc:
                    print(f"  [frame {grp.label}] ERROR: {exc}", file=sys.stderr)

        frame_counts.append(frame_count)
        save_global_chart(dataset, frame_counts[c], output_data_paths[c])
        print("Dataset " + str(Path(input_data_paths[c]).parent) + " Done.\n")

        c += 1


if __name__ == "__main__":
    main()