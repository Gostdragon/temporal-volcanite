from pathlib import Path

import pandas as pd


ROOT_DIR = Path(__file__).resolve().parent
RESULTS_DIR = ROOT_DIR / "results" / "compression-temporal-eval"
OUTPUT_FILE = ROOT_DIR / "results" / "palette_duplicates.csv"
LATEX_OUTPUT_FILE = ROOT_DIR / "results" / "tables" / "tab-palette-duplicates.tex"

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

EXPORT_COLUMNS = [
    "Data Set Name",
    "Config",
    "Operations",
    # "Encoder",
    "Keyframe Encoder",
    "Palette Duplicates",
]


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


def replace_name(value) -> str:
    return REPLACE_NAMES.get(str(value), str(value))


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


def build_palette_duplicates_table(files: list[Path]) -> pd.DataFrame:
    frames = []

    for dataset_order, file in enumerate(files):
        data_df = pd.read_csv(file, comment="#")
        data_df = data_df[
            (data_df["Freq-Sampling"] == "fs_1")
            & (data_df["Temp-Freq-Sampling"] == "tfs_1")
            & (data_df["Operations"].isin(
                ["pxyzls", "pxyzlstltxtytztstdxtdytdz"])
            & (data_df["Encoding Mode"] == "tmp-Byte")
            )
        ].copy()

        data_df["Data Set Name"] = data_df["Data Set"].map(replace_name)
        data_df["Dataset Order"] = dataset_order
        data_df["Config"] = (
            data_df["Freq-Sampling"] + "_" + data_df["Temp-Freq-Sampling"]
        )
        data_df["Operations"] = data_df["Operations"].map(format_operation_label)
        data_df["Encoder"] = data_df["Encoding Mode"].map(format_encoder_label)
        data_df["Keyframe Encoder"] = data_df["Keyframe Mode"].map(format_encoder_label)
        data_df["Palette Duplicates"] = data_df["Palette Duplicates avg"]

        frames.append(data_df[EXPORT_COLUMNS + ["Dataset Order"]])

    table_df = pd.concat(frames, ignore_index=True)
    table_df = table_df.sort_values(
        by=["Dataset Order", "Palette Duplicates"],
        kind="stable",
        ignore_index=True,
    )
    return table_df[EXPORT_COLUMNS]


def write_latex_table(table_df: pd.DataFrame, output_file: Path) -> None:
    output_file.parent.mkdir(parents=True, exist_ok=True)

    with open(output_file, "w") as file:
        file.write("\\begin{tabular}{llllr}\n")
        file.write(
            # "\\shortstack{Data Set} & Config & Operations & Encoder "
            "\\shortstack{Data Set} & Config & Operations "
            "& \\shortstack{Keyframe\\\\Encoder} "
            "& \\shortstack{Palette\\\\Duplicates} \\\\\n"
        )
        file.write("\\midrule\n")

        previous_dataset = None
        for _, row in table_df.iterrows():
            current_dataset = row["Data Set Name"]
            if previous_dataset is not None and current_dataset != previous_dataset:
                file.write("\\midrule\n")

            file.write(
                "\\dataNameFromCSV{"
                + latex_escape(row["Data Set Name"])
                + "} & "
                + latex_escape(row["Config"])
                + " & "
                + latex_escape(row["Operations"])
                + " & "
                # + latex_escape(row["Encoder"])
                # + " & "
                + latex_escape(row["Keyframe Encoder"])
                + " & "
                + f"{row['Palette Duplicates']:.3f}"
                + " \\\\\n"
            )
            previous_dataset = current_dataset

        file.write("\\end{tabular}\n")


def main() -> None:
    table_df = build_palette_duplicates_table(FILES)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        table_df.to_csv(OUTPUT_FILE, index=False)
        csv_exported = True
    except PermissionError:
        csv_exported = False

    write_latex_table(table_df, LATEX_OUTPUT_FILE)
    print(table_df.to_string(index=False))
    if csv_exported:
        print(f"\nExported {len(table_df)} rows to {OUTPUT_FILE}")
    else:
        print(f"\nSkipped locked CSV file: {OUTPUT_FILE}")
    print(f"Exported LaTeX table to {LATEX_OUTPUT_FILE}")


if __name__ == "__main__":
    main()
