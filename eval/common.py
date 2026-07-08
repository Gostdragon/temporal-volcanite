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

from volcanite.volcaniteeval import VolcaniteArg
from pathlib import Path

def data_specific_rendering_args(data : str, cache_palette : bool = True, stream_lod : bool = True, cache_size : bool = True) -> list[VolcaniteArg]:
    vargs = []

    if cache_palette:
        if data == "Motta2019" or data == "Griesser2022-sample" or data == "H01-wm"\
            or data == "pa66" or data == "fiber" or data == "H01-bloodvessel":
            vargs.append(VolcaniteArg("--cache-palette"))

    if stream_lod:
        if data == "H01-wm":
            vargs.append(VolcaniteArg("--stream-lod"))

    if cache_size:
        if data == "Motta2019":
            vargs.append(VolcaniteArg("--cache-size 1024"))
        elif data == "Griesser2022-sample":
            vargs.append(VolcaniteArg("--cache-size 2048"))
        else:
            vargs.append(VolcaniteArg("--cache-size 4095"))

    return vargs


def data_specific_compression_args(data: str, volume_data_dir: Path | None = None, brick_size: bool = True, operations: bool = True):
    vargs = []

    if brick_size:
        if data in ["Motta2019","Griesser2022-sample","H01-wm","H01-bloodvessel"]:
            vargs.append(VolcaniteArg.args_brick_size["64"])
        else:
            vargs.append(VolcaniteArg.args_brick_size["32"])

    if operations:
        # -- Cache Packing Effect --
        # No ratio difference with Pdelta:                          Ara2016 Wolny2020 azba fiber
        # Better cache-palette packing ratio with unlimited Delta:  cells
        #
        # -- Compression Rate Effect --
        # diff[none, d-]: << 0 use any delta here       diff[d, d-] > 0: use new d
        # xtm-battery                     -0.242136     0.0
        # pa66                            -0.165266     0.0
        # cells                           -0.073341     0.37
        # H01-wm                          -0.073179     -0.01833
        # fiber                           -0.032356     -0.000355
        # Motta2019-small                 -0.022406     -0.064437
        # liconn                          -0.019662     -0.001779
        # Griesser2022-validation         -0.012789     -0.000106
        # Ara2016                         -0.011444     -0.000072
        # Wolny2020                       -0.009742     -0.000092
        # Motta2019                       -0.008618     -0.022149
        # azba                            -0.008513     -0.000060
        # ---- no relevant effect:
        # Griesser2022-sample             -0.000482      0.000000
        # H01-bloodvessel                 -0.000012      0.000000

        # unlimited Palette delta (optimal for cache paletting, minimal palette size)
        if data in ["cells", "H01-wm", "Motta2019", "Motta2019-small", "liconn"]:
            op_delta = "d"
        # no Palette delta (faster rendering)
        elif data in ["Griesser2022-sample", "H01-bloodvessel"]:
            op_delta = ""
        # limited Palette delta (possibly slightly better rendering and compression performance)
        else:
            op_delta = "d-"
    
        vargs.append(VolcaniteArg(f"-o pnl{op_delta}s"))

    # input file path(s) and last chunk index (as created by download_evaluation_data.py)
    if volume_data_dir:
        _chunked = None
        _input_path = None
        if data == "azba":
            _input_path = volume_data_dir / data / "azba.hdf5"
        elif data == "Ara2016":
            _chunked = (2,1,2)
            _input_path = volume_data_dir / data / "Ara2016_x{}y{}z{}.hdf5"
        elif data == "pa66":
            _input_path = volume_data_dir / data / "pa66_segm.hdf5"
        elif data == "Wolny2020":
            _input_path = volume_data_dir / data / "Wolny2020.hdf5"
        elif data == "Griesser2022-validation":
            _chunked = (1,1,0)
            _input_path = volume_data_dir / data / "Griesser2022-validation_x{}y{}z{}.hdf5"
        elif data == "xtm-battery":
            _input_path = volume_data_dir / data / "xtm-battery.hdf5"
        elif data == "Motta2019-small":
            _input_path = volume_data_dir / data / "Motta2019_x2y3z2.hdf5"
        elif data == "cells":
            _input_path = volume_data_dir / data / "cells_055.hdf5"
        elif data == "fiber":
            _input_path = volume_data_dir / data / "maurer_glassfiberpolymer.hdf5"
        elif data == "Motta2019":
            _chunked = (5,8,3)
            _input_path = volume_data_dir / data / "x{}y{}z{}.hdf5"
        elif data == "H01-wm":
            _chunked = (9,9,5)
            _input_path = volume_data_dir / data / "H01-wm_x{}y{}z{}.hdf5"
        elif data == "H01-bloodvessel":
            _chunked = (9,9,0)
            _input_path = volume_data_dir / data / "H01-bloodvessel_x{}y{}z{}.hdf5"
        elif data == "liconn":
            _chunked = (3,4,0)
            _input_path = volume_data_dir / data / "liconn_x{}y{}z{}.hdf5"
        elif data == "Griesser2022-sample":
            _chunked = (9,3,2)
            _input_path = volume_data_dir / data / "Griesser2022-sample_x{}y{}z{}.hdf5"

        if not _input_path:
            raise ValueError(f"No input volume path found for {data}.")
        
        if _chunked:
            vargs.append(VolcaniteArg(["--chunked", f"{_chunked[0]},{_chunked[1]},{_chunked[2]}", str(_input_path)]))
        else:
            vargs.append(VolcaniteArg([str(_input_path)]))

    return vargs


def temporal_data_specific_compression_args(data: str, volume_data_dir: Path | None = None, brick_size: bool = True,
                                            export_operations: bool = True, export_kfRatios: bool = True, export_frequencies: bool = False):
    vargs = []

    # input file path(s)
    if volume_data_dir:
        _input_path = None
        _csgv_out_path = None
        _freq_output_path = None
        if data == "synth20" or data == "synth20b":
            return [VolcaniteArg.args_datasynth_temp[data]]
        elif data == "spherical":
            _input_path = volume_data_dir / data / "data" / "output_cells-{:04}.hdf5"
            _csgv_out_path = volume_data_dir / data / "output_cells.csgv"
            _freq_output_path = volume_data_dir / data / "output_cells_csgv.cfrg"
        elif data == "spherical_newpheno":
            _input_path = volume_data_dir / data / "data" / "output_cells-{:04}.hdf5"
            _csgv_out_path = volume_data_dir / data / "output_cells.csgv"
            _freq_output_path = volume_data_dir / data / "output_cells_csgv.cfrg"
        elif data == "spherical_large":
            _input_path = volume_data_dir / data / "data" / "output_cells-{:04}.hdf5"
            _csgv_out_path = volume_data_dir / data / "output_cells.csgv"
            _freq_output_path = volume_data_dir / data / "output_cells_csgv.cfrg"
        elif data == "tumor":
            _input_path = volume_data_dir / data / "data" / "output_cells-{:04}.hdf5"
            _csgv_out_path = volume_data_dir / data / "output_cells.csgv"
            _freq_output_path = volume_data_dir / data / "output_cells_csgv.cfrg"
        elif not _input_path:
            raise ValueError(f"No input volume path found for {data}.")

        vargs.append(VolcaniteArg([str(_input_path)]))
        if export_frequencies and _freq_output_path:
            vargs.append(VolcaniteArg(["--precomputed-frequencies", str(_freq_output_path)]))
        if _csgv_out_path:
            vargs.append(VolcaniteArg(["-c", str(_csgv_out_path)]))

        if export_operations:
            _export_operations_path = None
            if data == "spherical":
                _export_operations_path = volume_data_dir / data / "operations"
            elif data == "spherical_newpheno":
                _export_operations_path = volume_data_dir / data / "operations"
            elif data == "spherical_large":
                _export_operations_path = volume_data_dir / data / "operations"
            elif data == "synth20b":
                export_operations_path = volume_data_dir / data / "operations"
            elif data == "synth20":
                export_operations_path = volume_data_dir / data / "operations"
            elif data == "tumor":
                _export_operations_path = volume_data_dir / data / "operations"
            elif not _export_operations_path:
                raise ValueError(f"No export_operations volume path found for {data}.")

            vargs.append(VolcaniteArg(["--export-operations", str(_export_operations_path)]))

        # if export_kfRatios:
        #     _export_kfRatios_path = None
        #     if data == "spherical":
        #         _export_kfRatios_path = volume_data_dir / data / "ratioKF"
        #     elif data == "spherical_newpheno":
        #         _export_kfRatios_path = volume_data_dir / data / "ratioKF"
        #     elif data == "spherical_large":
        #         _export_kfRatios_path = volume_data_dir / data / "ratioKF"
        #     elif data == "tumor":
        #         _export_kfRatios_path = volume_data_dir / data / "ratioKF"
        #     elif not _export_kfRatios_path:
        #         raise ValueError(f"No export_RatioKF volume path found for {data}.")
        #
        #     vargs.append(VolcaniteArg(["--export-kfRatios", str(_export_kfRatios_path)]))

    return vargs


def is_bigdataataset(data : str) -> bool:
    """
    :returns: True if this is a large data set (Griesser2022-Sample, H01-WM, Motta2019).
    Use this to skip large data sets in evaluation scripts.
    """

    return data.lower() in ["griesser2022-sample","h01-wm","motta2019"]

