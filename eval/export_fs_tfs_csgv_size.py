from pathlib import Path
import re

import pandas as pd


ROOT_DIR = Path(__file__).resolve().parent
RESULTS_DIR = ROOT_DIR / "results" / "compression-temporal-eval"
CSV_OUTPUT_FILE = ROOT_DIR / "results" / "fs_tfs_csgv_size.csv"
LATEX_OUTPUT_FILE = ROOT_DIR / "results" / "tables" / "tab-fs-tfs-csgv-size.tex"

ENCODERS = ["tmp-Byte", "tmp-Byte-trANS"]
KEYFRAME_MODE = "EquidistantKF"
OPERATION = "ot"

OPERATION_REPLACEMENTS = [
    ("txtytz", "tn"),
    ("tdxtdytdz", "td"),
    ("tltntstd", "t"),
    ("xyz", "n"),
    ("pnls", "o"),
]

ENCODER_REPLACEMENTS = [
    ("tmp-Byte-trANS", "tmp_byte_trANS"),
    ("tmp-Byte", "tmp_byte"),
    ("EquidistantKF", "EQ_KF"),
]

REPLACE_NAMES = {
    "spherical": "Spherical",
    "spherical_newpheno": "Spherical newpheno",
    "spherical_large": "Spherical large",
    "synth20": "Synth",
    "synth20b": "Synth big",
    "tumor": "Tumor",
}

FILES = [
    RESULTS_DIR / "spherical" / "compression-temporal-eval.csv",
    RESULTS_DIR / "spherical_newpheno" / "compression-temporal-eval.csv",
    RESULTS_DIR / "spherical_large" / "compression-temporal-eval.csv",
    RESULTS_DIR / "synth20" / "compression-temporal-eval.csv",
    RESULTS_DIR / "synth20b" / "compression-temporal-eval.csv",
    RESULTS_DIR / "tumor" / "compression-temporal-eval.csv",
]

EXPORT_COLUMNS = ["name", "encoder", "fs", "tfs", "csgv_size"]


def replace_name(value) -> str:
    return REPLACE_NAMES.get(str(value), str(value))


def format_operation_label(value) -> str:
    label = str(value)

    for old, new in OPERATION_REPLACEMENTS:
        label = label.replace(old, new)

    return label


def format_encoder_label(value) -> str:
    label = str(value)

    for old, new in ENCODER_REPLACEMENTS:
        label = label.replace(old, new)

    return label


def sampling_index(value: str, prefix: str) -> int:
    match = re.fullmatch(rf"{prefix}_(\d+)", str(value))
    if match is None:
        raise ValueError(f"Expected {prefix}_i sampling value, got {value!r}")

    return int(match.group(1))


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


def build_fs_tfs_csgv_size_table(files: list[Path]) -> pd.DataFrame:
    frames = []

    for dataset_order, file in enumerate(files):
        data_df = pd.read_csv(file, comment="#")
        data_df["Operation Name"] = data_df["Operations"].map(format_operation_label)
        data_df = data_df[
            data_df["Encoding Mode"].isin(ENCODERS)
            & (data_df["Keyframe Mode"] == KEYFRAME_MODE)
            & (data_df["Operation Name"] == OPERATION)
        ].copy()

        data_df["Dataset Order"] = dataset_order
        data_df["name"] = data_df["Data Set"].map(replace_name)
        data_df["encoder"] = data_df["Encoding Mode"].map(format_encoder_label)
        data_df["fs"] = data_df["Freq-Sampling"].map(
            lambda value: sampling_index(value, "fs")
        )
        data_df["tfs"] = data_df["Temp-Freq-Sampling"].map(
            lambda value: sampling_index(value, "tfs")
        )
        data_df["csgv_size"] = data_df["CSGV Size [GB]"]

        frames.append(data_df[EXPORT_COLUMNS + ["Dataset Order"]])

    table_df = pd.concat(frames, ignore_index=True)
    table_df = table_df.sort_values(
        by=["Dataset Order", "encoder", "fs", "tfs"],
        kind="stable",
        ignore_index=True,
    )
    return table_df[EXPORT_COLUMNS]


def write_latex_table(table_df: pd.DataFrame, output_file: Path) -> None:
    output_file.parent.mkdir(parents=True, exist_ok=True)

    with open(output_file, "w") as file:
        file.write("\\begin{tabular}{llrrr}\n")
        file.write("Name & Encoder & fs & tfs & \\shortstack{CSGV\\\\Size} \\\\\n")
        file.write("\\midrule\n")

        previous_name = None
        for _, row in table_df.iterrows():
            current_name = row["name"]
            if previous_name is not None and current_name != previous_name:
                file.write("\\midrule\n")

            file.write(
                latex_escape(row["name"])
                + " & "
                + latex_escape(row["encoder"])
                + " & "
                + f"{row['fs']}"
                + " & "
                + f"{row['tfs']}"
                + " & "
                + f"{row['csgv_size']:.6f}"
                + " \\\\\n"
            )
            previous_name = current_name

        file.write("\\end{tabular}\n")


def main() -> None:
    table_df = build_fs_tfs_csgv_size_table(FILES)

    CSV_OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    table_df.to_csv(CSV_OUTPUT_FILE, index=False)
    write_latex_table(table_df, LATEX_OUTPUT_FILE)

    print(table_df.to_string(index=False))
    print(f"\nExported {len(table_df)} rows to {CSV_OUTPUT_FILE}")
    print(f"Exported LaTeX table to {LATEX_OUTPUT_FILE}")


if __name__ == "__main__":
    main()
