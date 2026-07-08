#  Copyright (C) 2026, Fabian Schiekel, Max Piochowiak, Karlsruhe Institute of Technology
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
import time
from itertools import chain
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from volcanite.volcaniteeval import VolcaniteArg, VolcaniteEvaluation, VolcaniteExec, VolcaniteLogFileCfg, \
    ExistingPolicy

from common import temporal_data_specific_compression_args


# This evaluation is separate from csgv-eval.py for these reasons:
# - it re-compresses all data for compression timings (therefore requiring the raw data not just csgv files)
# - it measures time to first frame (incl. compression), therefore --stream-lod is only applied to relevant data

@dataclass
class VolcaniteConfig:
    freq_sampling: int
    temp_freq_sampling: int
    operations: str
    temp_encoder: int
    keyframe_encoder: int = 1
    relabel: bool = True
    export_operations: bool = True


configs: dict[str, list[VolcaniteConfig]]

# synth
shared_config = [
    # compare subsampling non-temporal
    VolcaniteConfig(8, 3, "o", 3, export_operations=False, relabel=False),
    VolcaniteConfig(8, 1, "o", 3, export_operations=False, relabel=False),
    VolcaniteConfig(1, 1, "o", 3, export_operations=False, relabel=False),
    VolcaniteConfig(1, 3, "o", 3, export_operations=False, relabel=False),
    VolcaniteConfig(1, 6, "o", 3, export_operations=False, relabel=False),
    VolcaniteConfig(1, 9, "o", 3, export_operations=False, relabel=False),

    # compare subsampling temporal
    VolcaniteConfig(8, 3, "pnlstltntdts", 5, relabel=False),
    VolcaniteConfig(8, 1, "pnlstltntdts", 5, relabel=False),
    # VolcaniteConfig(1, 1, "pnlstltntdts", 5, relabel=False), # -> equal to later config
    VolcaniteConfig(1, 3, "pnlstltntdts", 5, relabel=False),
    VolcaniteConfig(1, 6, "pnlstltntdts", 5, relabel=False),
    VolcaniteConfig(1, 9, "pnlstltntdts", 5, relabel=False),
    VolcaniteConfig(1, 37, "pnlstltntdts", 5, relabel=False, export_operations=False),

    VolcaniteConfig(8, 3, "pnlstltntdts", 4, relabel=False),
    VolcaniteConfig(8, 1, "pnlstltntdts", 4, relabel=False),
    VolcaniteConfig(1, 1, "pnlstltntdts", 4, relabel=False),
    VolcaniteConfig(1, 3, "pnlstltntdts", 4, relabel=False),
    VolcaniteConfig(1, 6, "pnlstltntdts", 4, relabel=False),
    VolcaniteConfig(1, 9, "pnlstltntdts", 4, relabel=False),
    VolcaniteConfig(1, 37, "pnlstltntdts", 4, relabel=False, export_operations=False),

    # compare encoder
    VolcaniteConfig(8, 3, "o", 3, export_operations=False, relabel=False),
    VolcaniteConfig(1, 1, "o", 3, export_operations=False, relabel=False),
    VolcaniteConfig(8, 3, "o", 4, relabel=False),
    VolcaniteConfig(1, 1, "o", 4, relabel=False),
    VolcaniteConfig(8, 3, "o", 5, relabel=False),
    VolcaniteConfig(1, 1, "o", 5, relabel=False),

    # different ops (w/o delta, relabel=False)
    VolcaniteConfig(1, 1, "pnlstltntdts", 5, relabel=False),  # all
    VolcaniteConfig(1, 1, "pnltltntdts", 5, relabel=False),  # no s
    VolcaniteConfig(1, 1, "pnlstltntd", 5, relabel=False),  # no ts
    VolcaniteConfig(1, 1, "pnltltntd", 5, relabel=False),  # no s, ts
    VolcaniteConfig(1, 1, "pnsltlts", 5, relabel=False),  # no tn, td
    VolcaniteConfig(1, 1, "pstltntdts", 5, relabel=False),  # no n, l,
    VolcaniteConfig(1, 1, "ptltntstd", 5, relabel=False),  # no n, l, s
    VolcaniteConfig(1, 1, "psltlts", 5, relabel=False),  # no n, tn, td
    VolcaniteConfig(1, 1, "psts", 5, relabel=False),  # no n, l, tl, tn, td
    VolcaniteConfig(1, 1, "ps", 5, relabel=False),  # no n, l, tl, tn, td, ts
    VolcaniteConfig(1, 1, "pts", 5, relabel=False),  # no n, l, s, tl, tn, td

    # keyframes
    VolcaniteConfig(1, 1, "pnlstltntdts", 5, keyframe_encoder=0, relabel=False),
    VolcaniteConfig(1, 1, "pt", 5, keyframe_encoder=0, relabel=False),
    # VolcaniteConfig(1, 1, "pnlstltntdts", 5, keyframe_encoder=1, relabel=False),
    # VolcaniteConfig(1, 1, "pt", 5, keyframe_encoder=1, relabel=False)
]

configs = {
    # "synth20b": shared_config,
    # "synth20": shared_config
}
# configs["a"] = [
#         VolcaniteConfig(1, 1, "pnltltntd", 5, keyframe_encoder=0),
# #     # VolcaniteConfig(1, 1, "o", 3, export_operations=False),
# #     VolcaniteConfig(1, 1, "o", 4, export_operations=False),
# #     VolcaniteConfig(1, 1, "o", 5, export_operations=False),
# #
# #     VolcaniteConfig(1, 1, "ot", 4, export_operations=False),
# #     VolcaniteConfig(1, 1, "ot", 5, export_operations=False),
#     ]

# spherical
configs["spherical"] = [
    # compare subsampling non-temporal
    # VolcaniteConfig(8, 3, "o", 3, export_operations=False), # -> equal to later config A
    VolcaniteConfig(8, 1, "o", 3, export_operations=False),
    # VolcaniteConfig(1, 1, "o", 3, export_operations=False), # -> equal to later config B
    VolcaniteConfig(1, 3, "o", 3, export_operations=False),
    VolcaniteConfig(1, 6, "o", 3, export_operations=False),
    VolcaniteConfig(1, 9, "o", 3, export_operations=False),

    # compare subsampling temporal
    VolcaniteConfig(8, 3, "pnlstltntdts", 5),
    VolcaniteConfig(8, 1, "pnlstltntdts", 5),
    # VolcaniteConfig(1, 1, "pnlstltntdts", 5), # -> equal to later config C
    VolcaniteConfig(1, 3, "pnlstltntdts", 5),
    VolcaniteConfig(1, 6, "pnlstltntdts", 5),
    VolcaniteConfig(1, 9, "pnlstltntdts", 5),

    VolcaniteConfig(8, 3, "pnlstltntdts", 4),
    VolcaniteConfig(8, 1, "pnlstltntdts", 4),
    VolcaniteConfig(1, 1, "pnlstltntdts", 4),
    VolcaniteConfig(1, 3, "pnlstltntdts", 4),
    VolcaniteConfig(1, 6, "pnlstltntdts", 4),
    VolcaniteConfig(1, 9, "pnlstltntdts", 4),

    # compare encoder
    VolcaniteConfig(8, 3, "o", 3, export_operations=False),  # A
    VolcaniteConfig(1, 1, "o", 3, export_operations=False),  # B
    VolcaniteConfig(8, 3, "o", 4),
    VolcaniteConfig(1, 1, "o", 4),
    VolcaniteConfig(8, 3, "o", 5),
    VolcaniteConfig(1, 1, "o", 5),

    # different ops (w/o delta)
    VolcaniteConfig(1, 1, "pnlstltntdts", 5),  # all # C
    VolcaniteConfig(1, 1, "pnltltntdts", 5),  # no s
    VolcaniteConfig(1, 1, "pnlstltntd", 5),  # no ts
    VolcaniteConfig(1, 1, "pnltltntd", 5),  # no s, ts
    VolcaniteConfig(1, 1, "pnsltlts", 5),  # no tn, td
    VolcaniteConfig(1, 1, "pstltntdts", 5),  # no n, l,
    VolcaniteConfig(1, 1, "ptltntstd", 5),  # no n, l, s # D
    VolcaniteConfig(1, 1, "psltlts", 5),  # no n, tn, td
    VolcaniteConfig(1, 1, "psts", 5),  # no n, l, tl, tn, td
    VolcaniteConfig(1, 1, "ps", 5),  # no n, l, tl, tn, td, ts
    VolcaniteConfig(1, 1, "pts", 5),  # no n, l, s, tl, tn, td

    # keyframes
    VolcaniteConfig(1, 1, "pnltltntd", 5, keyframe_encoder=0),
    VolcaniteConfig(1, 1, "pnlstltntdts", 5, keyframe_encoder=0),
    VolcaniteConfig(1, 1, "pt", 5, keyframe_encoder=0),
    # VolcaniteConfig(1, 1, "pnlstltntdts", 5, keyframe_encoder=1), #equal to C
    # VolcaniteConfig(1, 1, "pt", 5, keyframe_encoder=1) # equal to D
]

# spherical_newpheno
configs["spherical_newpheno"] = [
    # compare subsampling non-temporal
    # VolcaniteConfig(8, 3, "o", 3, export_operations=False),  # -> equal to later config A
    VolcaniteConfig(8, 1, "o", 3, export_operations=False),
    # VolcaniteConfig(1, 1, "o", 3, export_operations=False), # -> equal to later config B
    VolcaniteConfig(1, 3, "o", 3, export_operations=False),
    VolcaniteConfig(1, 6, "o", 3, export_operations=False),
    VolcaniteConfig(1, 9, "o", 3, export_operations=False),

    # compare subsampling temporal
    VolcaniteConfig(8, 3, "pnlstltntdts", 5),
    VolcaniteConfig(8, 1, "pnlstltntdts", 5),
    # VolcaniteConfig(1, 1, "pnlstltntdts", 5), # -> equal to later config C
    VolcaniteConfig(1, 3, "pnlstltntdts", 5),
    VolcaniteConfig(1, 6, "pnlstltntdts", 5),
    VolcaniteConfig(1, 9, "pnlstltntdts", 5),

    VolcaniteConfig(8, 3, "pnlstltntdts", 4),
    VolcaniteConfig(8, 1, "pnlstltntdts", 4),
    VolcaniteConfig(1, 1, "pnlstltntdts", 4),
    VolcaniteConfig(1, 3, "pnlstltntdts", 4),
    VolcaniteConfig(1, 6, "pnlstltntdts", 4),
    VolcaniteConfig(1, 9, "pnlstltntdts", 4),

    # compare encoder
    VolcaniteConfig(8, 3, "o", 3, export_operations=False),  # A
    VolcaniteConfig(1, 1, "o", 3, export_operations=False),  # B
    VolcaniteConfig(8, 3, "o", 4),
    VolcaniteConfig(1, 1, "o", 4),
    VolcaniteConfig(8, 3, "o", 5),
    VolcaniteConfig(1, 1, "o", 5),

    # different ops (w/o delta)
    VolcaniteConfig(1, 1, "pnlstltntdts", 5),  # all C
    VolcaniteConfig(1, 1, "pnltltntdts", 5),  # no s
    VolcaniteConfig(1, 1, "pnlstltntd", 5),  # no ts
    VolcaniteConfig(1, 1, "pnltltntd", 5),  # no s, ts
    VolcaniteConfig(1, 1, "pnsltlts", 5),  # no tn, td
    VolcaniteConfig(1, 1, "pstltntdts", 5),  # no n, l,
    VolcaniteConfig(1, 1, "ptltntstd", 5),  # no n, l, s
    VolcaniteConfig(1, 1, "psltlts", 5),  # no n, tn, td
    VolcaniteConfig(1, 1, "psts", 5),  # no n, l, tl, tn, td
    VolcaniteConfig(1, 1, "ps", 5),  # no n, l, tl, tn, td, ts
    VolcaniteConfig(1, 1, "pts", 5),  # no n, l, s, tl, tn, td

    # keyframes
    VolcaniteConfig(1, 1, "pnltltntd", 5, keyframe_encoder=0),
    VolcaniteConfig(1, 1, "pnlstltntdts", 5, keyframe_encoder=0),
    VolcaniteConfig(1, 1, "pt", 5, keyframe_encoder=0),
    # VolcaniteConfig(1, 1, "pnlstltntdts", 5, keyframe_encoder=1), #equal to all
    # VolcaniteConfig(1, 1, "pt", 5, keyframe_encoder=1) # equal to # no n, l, s
]

# spherical_large
configs["spherical_large"] = [
    # compare subsampling non-temporal
    # VolcaniteConfig(8, 3, "o", 3, export_operations=False),
    # VolcaniteConfig(8, 1, "o", 3, export_operations=False),
    # VolcaniteConfig(1, 1, "o", 3, export_operations=False), # -> equal to A
    # VolcaniteConfig(1, 3, "o", 3, export_operations=False),
    # VolcaniteConfig(1, 6, "o", 3, export_operations=False),
    VolcaniteConfig(1, 9, "o", 3, export_operations=False),

    # compare subsampling temporal
    # VolcaniteConfig(8, 3, "pnlstltntdts", 5), # -> failed because subsampling is to bad
    # VolcaniteConfig(8, 1, "pnlstltntdts", 5), # -> failed because subsampling is to bad
    # VolcaniteConfig(1, 1, "pnlstltntdts", 5), # -> equal to later config B
    VolcaniteConfig(1, 3, "pnlstltntdts", 5),
    VolcaniteConfig(1, 6, "pnlstltntdts", 5),
    VolcaniteConfig(1, 9, "pnlstltntdts", 5),
    VolcaniteConfig(1, 3, "pnlstltntdts", 5),
    VolcaniteConfig(1, 6, "pnlstltntdts", 5),
    # VolcaniteConfig(8, 1, "pnlstltntdts", 5), # -> failed because subsampling is to bad
    VolcaniteConfig(1, 90, "pnlstltntdts", 5, export_operations=False),

    # VolcaniteConfig(8, 3, "pnlstltntdts", 4), # -> failed because subsampling is to bad
    # VolcaniteConfig(8, 1, "pnlstltntdts", 4), # -> failed because subsampling is to bad
    VolcaniteConfig(1, 1, "pnlstltntdts", 4),
    VolcaniteConfig(1, 3, "pnlstltntdts", 4),
    VolcaniteConfig(1, 6, "pnlstltntdts", 4),
    VolcaniteConfig(1, 9, "pnlstltntdts", 4),
    VolcaniteConfig(1, 3, "pnlstltntdts", 4),
    VolcaniteConfig(1, 6, "pnlstltntdts", 4),
    # VolcaniteConfig(8, 1, "pnlstltntdts", 4), # -> failed because subsampling is to bad
    VolcaniteConfig(1, 90, "pnlstltntdts", 4, export_operations=False),

    # compare encoder
    # VolcaniteConfig(8, 3, "o", 3, export_operations=False),
    VolcaniteConfig(1, 1, "o", 3, export_operations=False),  # A
    VolcaniteConfig(8, 3, "o", 4),
    VolcaniteConfig(1, 1, "o", 4),
    VolcaniteConfig(8, 3, "o", 5),
    VolcaniteConfig(1, 1, "o", 5),

    # different ops (w/o delta)
    VolcaniteConfig(1, 1, "pnlstltntdts", 5),  # all # B
    VolcaniteConfig(1, 1, "pnltltntdts", 5),  # no s
    VolcaniteConfig(1, 1, "pnlstltntd", 5),  # no ts
    VolcaniteConfig(1, 1, "pnltltntd", 5),  # no s, ts
    VolcaniteConfig(1, 1, "pnsltlts", 5),  # no tn, td
    VolcaniteConfig(1, 1, "pstltntdts", 5),  # no n, l,
    VolcaniteConfig(1, 1, "ptltntstd", 5),  # no n, l, s
    VolcaniteConfig(1, 1, "psltlts", 5),  # no n, tn, td

    VolcaniteConfig(1, 1, "psts", 5),  # no n, l, tl, tn, td
    VolcaniteConfig(1, 1, "ps", 5),  # no n, l, tl, tn, td, ts
    VolcaniteConfig(1, 1, "pts", 5),  # no n, l, s, tl, tn, td

    # keyframes
    VolcaniteConfig(1, 1, "pnlstltntdts", 5, keyframe_encoder=0),
    VolcaniteConfig(1, 1, "pt", 5, keyframe_encoder=0),
    # VolcaniteConfig(1, 1, "pnlstltntdts", 5, keyframe_encoder=1), #equal to all
    # VolcaniteConfig(1, 1, "pt", 5, keyframe_encoder=1) # equal to # no n, l, s
]

configs["tumor"] = [
    VolcaniteConfig(8, 1, "ot", 4),
    VolcaniteConfig(1, 3, "ot", 4),
    VolcaniteConfig(1, 6, "ot", 4),
    VolcaniteConfig(1, 9, "ot", 4),
    VolcaniteConfig(8, 3, "ot", 4),
    VolcaniteConfig(1, 20, "ot", 4),

    VolcaniteConfig(8, 1, "ot", 5),
    VolcaniteConfig(1, 3, "ot", 5),
    VolcaniteConfig(1, 6, "ot", 5),
    VolcaniteConfig(1, 9, "ot", 5),
    VolcaniteConfig(8, 3, "ot", 5),
    VolcaniteConfig(1, 20, "ot", 5),

    # compare subsampling non-temporal, not created and evaluated
    # VolcaniteConfig(8, 3, "o", 3, export_operations=False), # equal to later config
    VolcaniteConfig(8, 1, "o", 3, export_operations=False),
    VolcaniteConfig(1, 1, "o", 3, export_operations=False),
    VolcaniteConfig(1, 3, "o", 3, export_operations=False),
    VolcaniteConfig(1, 6, "o", 3, export_operations=False),
    VolcaniteConfig(1, 9, "o", 3, export_operations=False),

    # compare encoder
    VolcaniteConfig(8, 3, "o", 3, export_operations=False),
    VolcaniteConfig(1, 1, "o", 3, export_operations=False),
    # see if compression is good enough and potentially rerun with compare subsampling non-temporal
    VolcaniteConfig(8, 3, "o", 4),
    VolcaniteConfig(1, 1, "o", 4),
    VolcaniteConfig(1, 1, "pnlstltntdts", 4),
    VolcaniteConfig(8, 3, "o", 5),
    VolcaniteConfig(1, 1, "o", 5),
    # VolcaniteConfig(1, 1, "pnlstltntdts", 5), # equal to later config

    # different ops (w/o delta)
    VolcaniteConfig(1, 1, "pnlstltntdts", 5),  # all
    VolcaniteConfig(1, 1, "pnltltntdts", 5),  # no s
    VolcaniteConfig(1, 1, "pnlstltntd", 5),  # no ts
    VolcaniteConfig(1, 1, "pnltltntd", 5),  # no s, ts
    VolcaniteConfig(1, 1, "pnsltlts", 5),  # no tn, td
    VolcaniteConfig(1, 1, "pts", 5),  # no n, l, s, tl, tn, td # too big for video eval but good worst case

    # keyframes
    VolcaniteConfig(1, 1, "pnlstltntdts", 5, keyframe_encoder=0),
    VolcaniteConfig(1, 1, "pt", 5, keyframe_encoder=0),

    # from here on too big to be rendered -> discard and do not evaluate
    # VolcaniteConfig(1, 1, "pstltntdts", 5),  # no n, l,
    # VolcaniteConfig(1, 1, "ptltntstd", 5),  # no n, l, s
    # VolcaniteConfig(1, 1, "psltlts", 5),  # no n, tn, td
    # VolcaniteConfig(1, 1, "psts", 5),  # no n, l, tl, tn, td
    # VolcaniteConfig(1, 1, "ps", 5),  # no n, l, tl, tn, td, ts

]
# tumor

if __name__ == "__main__":
    # iterate over all configuration combinations and execute Volcanite
    # (precomputed csgv files are not actually loaded)
    for arg_dataset in chain(VolcaniteArg.args_datasynth_temp.values(),
                             VolcaniteArg.args_temporal_datasets.values()):

        # set up the evaluation output directory and the log files
        evaluation_name = Path(__file__).stem
        with (VolcaniteEvaluation(eval_out_directory=f"./results/{evaluation_name}/{arg_dataset.identifier}",
                                 existing_policy=ExistingPolicy.APPEND,
                                 eval_name=evaluation_name,
                                 log_files=[VolcaniteLogFileCfg(f"{evaluation_name}.csv",
                                                                fmts=[
                                                                    "{operation_mask},{encoding_mode},{keyframe_mode},{frames},{volume_dim_x},{volume_dim_y},{volume_dim_z},{volume_labels},{orig_gb},{orig_bits_per_voxel},"
                                                                    "{csgv_header_gb},{csgv_gb},{csgv_bits_per_voxel},{comprate_pcnt},{csgv_detail_gb},{csgv_detail_pcnt},"
                                                                    "{comp_prepass_s},{comp_mainpass_s},{comp_s},{comp_with_fileio_s},{time_to_first_frame_s},"
                                                                    "{brick_palette_size_min},{brick_palette_size_avg},{brick_palette_size_max},"
                                                                    "{brick_palette_duplicates_min},{brick_palette_duplicates_avg},{brick_palette_duplicates_max},"
                                                                    "{brick_labels_min},{brick_labels_avg},{brick_labels_max}"],
                                                                headers=[
                                                                    "Data Set,Freq-Sampling,Temp-Freq-Sampling,Operations,Encoding Mode,Keyframe Mode,Frames,DimX,DimY,DimZ,Labels,Orig Size [GB],Orig bits/voxel,"
                                                                    "CSGV Header Size [GB],CSGV Size [GB],CSGV bits/voxel,Compression Rate [Pcnt],Detail Encoding Size [GB],Detail Encoding [Pcnt],"
                                                                    "Compression Time Prepass [s],Compression Main [s],Compression Time Total [s],Compression Time Total with IO [s],Time To First Frame [s],"
                                                                    "Palette Length min,Palette Length avg,Palette Length max,"
                                                                    "Palette Duplicates min,Palette Duplicates avg,Palette Duplicates max,"
                                                                    "Brick Labels min,Brick Labels avg,Brick Labels max"])],
                                 enable_log=True, dry_run=False) as evaluation):

            volcanite = VolcaniteExec(evaluation, build_subdir="cmake-build-release")
            volcanite.checkout_and_build()

            # print evaluation information to console
            print("\n" + volcanite.info_str())
            print("\n".join(volcanite.logs_info_str()))

            print("Data sets: " + ', '.join(
                sorted([args.identifier for args in VolcaniteArg.args_temporal_datasets.values()])), end="\n\n")

            # if (arg_dataset.identifier == "spherical_large" ) or (arg_dataset.identifier.startswith("synth")):
            if (arg_dataset.identifier.startswith("synth")):
            # if (arg_dataset.identifier == "spherical_newpheno") or (arg_dataset.identifier == "spherical"):
            # if not (arg_dataset.identifier == "spherical_large"):
                continue

            # log a time stamp
            evaluation.get_log().log_manual("# " + datetime.now().strftime("%Y.%m.%d-%H:%M:%S"))

            for config in configs[arg_dataset.identifier]:
                # for config in configs["a"]:
                if not config.temp_freq_sampling > 10:
                    continue
                print(config)

                # the raw input data and compression parameters for the compression.
                args_data_input = temporal_data_specific_compression_args(arg_dataset.identifier,
                                                                          volume_data_dir=VolcaniteArg.get_csgv_directory(),
                                                                          export_operations=config.export_operations)
                # export_operations=config.export_operations==False)
                arg_encoder = VolcaniteArg.arg_temporal(config.temp_encoder, config.keyframe_encoder)
                arg_sampling = VolcaniteArg.arg_subsampling(str(config.freq_sampling))
                arg_temp_sampling = VolcaniteArg.arg_temp_subsampling(str(config.temp_freq_sampling))
                arg_operations = VolcaniteArg.arg_operations(config.operations)
                arg_kf_ratio = VolcaniteArg(
                    ["--export-kfRatios", str(VolcaniteArg.get_csgv_directory() / arg_dataset.identifier / "ratioKF")])
                vargs = [VolcaniteArg.args_temporal["temporal-compression"],
                         arg_sampling, arg_temp_sampling, arg_operations, arg_kf_ratio]

                arg_relabel = [] if arg_dataset.identifier.startswith("synth") else [
                    VolcaniteArg.args_default["relabel"]] if config.relabel else []
                vargs += arg_relabel

                # the first column is written from the python script
                evaluation.get_log().log_manual(arg_dataset.identifier + ",", end="")
                evaluation.get_log().log_manual("fs_" + str(config.freq_sampling) + ",", end="")
                evaluation.get_log().log_manual("tfs_" + str(config.temp_freq_sampling) + ",", end="")
                # execute Volcanite and pass the Volcanite log file into which the results are appended
                volcanite.exec(args_data_input + arg_encoder + vargs, eval_name=arg_dataset.identifier)

                time.sleep(10)
                # break
