import re
from dataclasses import dataclass
from itertools import chain
from datetime import datetime
from pathlib import Path
from volcanite.volcaniteeval import VolcaniteArg, VolcaniteEvaluation, VolcaniteExec, VolcaniteLogFileCfg, ExistingPolicy


from common import data_specific_rendering_args

@dataclass
class VolcaniteConfig:
    freq_sampling: int
    temp_freq_sampling: int
    operations: str
    temp_encoder: int
    keyframe_encoder: int = 0
    relabel: bool = True
    export_operations: bool = True

# synth
shared_config = [
    # compare subsamling
    # VolcaniteConfig(8, 3, "o", 3, False), -> currently broken
    # VolcaniteConfig(1, 1, "o", 3, False),

    # compare different encoders
    VolcaniteConfig(1, 1, "pnlstltntdts", 4, relabel=False),
    VolcaniteConfig(1, 1, "pnlstltntdts", 5, relabel=False),
]

configs = {
    "synth20b": shared_config,
    "synth20": shared_config
}

if __name__ == "__main__":

    # set up the evaluation output directory and the log files
    evaluation_name = Path(__file__).stem
    with (VolcaniteEvaluation(eval_out_directory=f"./results/{evaluation_name}/", existing_policy=ExistingPolicy.APPEND,
                                        eval_name=evaluation_name,
                                        log_files=[VolcaniteLogFileCfg(f"{evaluation_name}.csv",
                                                              fmts=["{frame_min_ms},{frame_avg_ms},{frame_max_ms},{frame_sdv_ms},{frame_med_ms},"
                                                                     + ",".join("{{frame_{:02}_ms}}".format(i) for i in range(16))],
                                                              headers=["Data Set,Shading Mode,frame min [ms],frame avg [ms],frame max [ms],stdv,frame med [ms],"
                                                                        + ",".join("Frame {:02}".format(i) for i in range(16))])],
                                        enable_log=True, dry_run=False) as evaluation):

        volcanite = VolcaniteExec(evaluation, build_subdir="cmake-build-release")
        volcanite.checkout_and_build()

        # print evaluation information to console
        print("\n" + volcanite.info_str())
        print("\n".join(volcanite.logs_info_str()))

        print("Data sets: " + ', '.join(sorted([args.identifier for args in VolcaniteArg.args_csgv_datasets.values()])), end="\n\n")

        # log a time stamp
        evaluation.get_log().log_manual("# " + datetime.now().strftime("%Y.%m.%d-%H:%M:%S"))

        # iterate over all configuration combinations and execute Volcanite
        for arg_data in VolcaniteArg.args_csgv_datasets.values():
            # if arg_data.identifier.startswith("+synth"):
            #     arg_encoder = VolcaniteArg.arg_temporal(config.temp_encoder)
            #     arg_sampling = VolcaniteArg.arg_subsampling(str(config.freq_sampling))
            #     arg_temp_sampling = VolcaniteArg.arg_temp_subsampling(str(config.temp_freq_sampling))
            #     arg_operations = VolcaniteArg.arg_operations(config.operations)
            #     vargs = [VolcaniteArg.args_temporal["temporal-compression"],
            #              arg_encoder, arg_sampling, arg_temp_sampling, arg_operations]
            #
            #     arg_relabel = [VolcaniteArg.args_default["relabel"]] if config.relabel else []
            #     vargs += arg_relabel
            arg_video_cfg = VolcaniteArg.arg_video_eval_cfg(rotation=(-360, 0), zoom=(0, 0), duration=120,
                                                            interpolant="smooth", edge=(0.05, 0.95),
                                                            duration_is_seconds=False, output_framerate=0,
                                                            # hardcoded time step count for each dataset
                                                            temporal=(0, 108 if arg_data.identifier == "spherical_large" else 52 if arg_data.identifier == "tumor" else 24))

            # load the .vcfg file for the data set (default perspective)
            arg_vcfg = VolcaniteArg.arg_config_import([arg_data])

            arg_shading = VolcaniteArg.args_shading["local"]
            # evaluate timings and export path as video
            arg_video_export = VolcaniteArg.arg_video_export([arg_data, arg_shading])
            arg_timing_export = VolcaniteArg.arg_timing_export([arg_data, arg_shading])

            vargs = [arg_data, arg_vcfg, arg_shading, arg_timing_export, arg_video_cfg
                     , arg_video_export
                     ] + data_specific_rendering_args(arg_data.identifier, cache_size=False if arg_data.identifier == "tumor" else True)
            if arg_data.identifier == "spherical_large":
                continue
            # continue if eval for that dataset does not already exist
            example_image_file_path = arg_video_export.args[1]
            example_image_file_path = re.sub("{:04}", lambda m: "0000", example_image_file_path)
            if not Path(example_image_file_path).exists():
                # log data set name
                evaluation.get_log().log_manual("# " + arg_data.identifier + " -----------------")

                # log a summary line of all arguments
                evaluation.get_log().log_manual("# " + VolcaniteArg.concat_ids(vargs))

                # the first two columns are written from the python script
                evaluation.get_log().log_manual(arg_data.identifier + "," + arg_shading.identifier + ",", end="")
                # execute Volcanite and pass the Volcanite log file into which the results are appended
                volcanite.exec(vargs)
