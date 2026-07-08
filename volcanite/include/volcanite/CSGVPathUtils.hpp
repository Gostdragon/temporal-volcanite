//  Copyright (C) 2024, Max Piochowiak, Karlsruhe Institute of Technology
//
//  This program is free software: you can redistribute it and/or modify
//  it under the terms of the GNU General Public License as published by
//  the Free Software Foundation, either version 3 of the License, or
//  (at your option) any later version.
//
//  This program is distributed in the hope that it will be useful,
//  but WITHOUT ANY WARRANTY; without even the implied warranty of
//  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
//  GNU General Public License for more details.
//
//  You should have received a copy of the GNU General Public License
//  along with this program.  If not, see <https://www.gnu.org/licenses/>.

#pragma once

#include "csgv_constants.incl"
#include "vvv/util/Paths.hpp"

#include <filesystem>
#include <fmt/core.h>
#include <string>
#include <utility>

using namespace vvv;

namespace volcanite {

/** Helper function to remove the file extension from a file path, e.g. test.abc -> test.*/
static std::string stripFileExtension(const std::string &path) {
    return path.substr(0, path.find_last_of('.'));
}

[[maybe_unused]]
static std::filesystem::path expandPath(std::string path) {
    if (path.empty())
        return "";
    while (path.find('~') != std::string::npos)
        path.replace(path.find('~'), 1, Paths::getHomeDirectory().string());
    // make path absolute and canonical
    return absolute(std::filesystem::weakly_canonical(path)).make_preferred();
}

static std::string expandPathStr(std::string path) {
    return expandPath(std::move(path)).generic_string();
}

static std::string formatChunkPath(const std::string &formatted_path, int x, int y, int z) {
    return fmt::vformat(formatted_path, fmt::make_format_args(x, y, z));
}

static std::string formatTemporalFilePath(const std::string &formatted_path, int frame) {
    return fmt::vformat(formatted_path, fmt::make_format_args(frame));
}

static std::string combinedPathForAllChunks(const std::string &formatted_path, int max_file_index_xyz[3]) {
    if (max_file_index_xyz[0] == 0 && max_file_index_xyz[1] == 0 && max_file_index_xyz[2] == 0) {
        return fmt::vformat(formatted_path, fmt::make_format_args(max_file_index_xyz[0],
                                                                  max_file_index_xyz[1],
                                                                  max_file_index_xyz[2]));
    } else {
        std::string str_x = "0-" + std::to_string(max_file_index_xyz[0]);
        std::string str_y = "0-" + std::to_string(max_file_index_xyz[1]);
        std::string str_z = "0-" + std::to_string(max_file_index_xyz[2]);
        return fmt::vformat(formatted_path, fmt::make_format_args(str_x, str_y, str_z));
    }
}

static std::string createOperationStringFromMask(uint32_t operation_mask) {
    std::string op_codes_str;
    if (operation_mask == 0)
        return "none";

    if (operation_mask == OP_ALL) {
        op_codes_str.append("c");
        op_codes_str.append("tl");
        op_codes_str.append("tn");
        op_codes_str.append("ts");
        op_codes_str.append("td");
        operation_mask &= ~OP_ALL;
    }
    if ((operation_mask & ~OP_TEMPORAL_BITS) == OP_ALL_WITHOUT_TEMPORAL) {
        op_codes_str.append("c");
        operation_mask &= ~OP_ALL_WITHOUT_TEMPORAL;
    }
    if (operation_mask == OP_ALL_WITHOUT_TEMPORAL_AND_DELTA) {
        op_codes_str.append("o");
        operation_mask &= ~OP_ALL_WITHOUT_TEMPORAL_AND_DELTA;
    }
    if (operation_mask & OP_PARENT_BIT) {
        op_codes_str.append("p");
        operation_mask &= ~OP_PARENT_BIT;
    }
    if (operation_mask & OP_NEIGHBOR_BITS) {
        op_codes_str.append("n");
        operation_mask &= ~OP_NEIGHBOR_BITS;
    }
    if (operation_mask & OP_NEIGHBORX_BIT) {
        op_codes_str.append("x");
        operation_mask &= ~OP_NEIGHBORX_BIT;
    }
    if (operation_mask & OP_NEIGHBORY_BIT) {
        op_codes_str.append("y");
        operation_mask &= ~OP_NEIGHBORY_BIT;
    }
    if (operation_mask & OP_NEIGHBORZ_BIT) {
        op_codes_str.append("z");
        operation_mask &= ~OP_NEIGHBORZ_BIT;
    }
    if (operation_mask & OP_PALETTE_LAST_BIT) {
        op_codes_str.append("l");
        operation_mask &= ~OP_PALETTE_LAST_BIT;
    }
    if (operation_mask & OP_USE_OLD_PAL_D_BIT || operation_mask & OP_PALETTE_D_BIT) {
        op_codes_str.append("d");
        operation_mask &= ~(OP_USE_OLD_PAL_D_BIT | OP_PALETTE_D_BIT);
    }
    if (operation_mask & OP_STOP_BIT) {
        op_codes_str.append("s");
        operation_mask &= ~OP_STOP_BIT;
    }
    if (operation_mask & OP_TEMPORAL_LAST_BIT) {
        op_codes_str.append("tl");
        operation_mask &= ~OP_TEMPORAL_LAST_BIT;
    }
    if (operation_mask & OP_TEMPORAL_NEIGHBORX_BIT) {
        op_codes_str.append("tx");
        operation_mask &= ~OP_TEMPORAL_NEIGHBORX_BIT;
    }
    if (operation_mask & OP_TEMPORAL_NEIGHBORY_BIT) {
        op_codes_str.append("ty");
        operation_mask &= ~OP_TEMPORAL_NEIGHBORY_BIT;
    }
    if (operation_mask & OP_TEMPORAL_NEIGHBORZ_BIT) {
        op_codes_str.append("tz");
        operation_mask &= ~OP_TEMPORAL_NEIGHBORZ_BIT;
    }
    if (operation_mask & OP_TEMPORAL_NEIGHBOR_BITS) {
        op_codes_str.append("tn");
        operation_mask &= ~OP_TEMPORAL_NEIGHBOR_BITS;
    }
    if (operation_mask & OP_TEMPORAL_STOP_BIT) {
        op_codes_str.append("ts");
        operation_mask &= ~OP_TEMPORAL_STOP_BIT;
    }
    if (operation_mask & OP_TEMPORAL_DELTA_BITS) {
        op_codes_str.append("td");
        operation_mask &= ~OP_TEMPORAL_DELTA_BITS;
    }
    if (operation_mask & OP_TEMPORAL_DELTA_X_BIT) {
        op_codes_str.append("tdx");
        operation_mask &= ~OP_TEMPORAL_DELTA_X_BIT;
    }
    if (operation_mask & OP_TEMPORAL_DELTA_Y_BIT) {
        op_codes_str.append("tdy");
        operation_mask &= ~OP_TEMPORAL_DELTA_Y_BIT;
    }
    if (operation_mask & OP_TEMPORAL_DELTA_Z_BIT) {
        op_codes_str.append("tdz");
        operation_mask &= ~OP_TEMPORAL_DELTA_Z_BIT;
    }

    return op_codes_str;
}

static std::string createTemporalFileSuffix(const uint32_t temp_frames, const uint32_t op_mask, const KeyframeMode keyframe_mode, const EncodingMode encoding_mode, const uint32_t frequency_subsampling, const uint32_t temporal_frequency_subsampling) {
    return "_f" + std::to_string(temp_frames) + "_" + createOperationStringFromMask(op_mask) + "_" +
        // (frequency_subsampling != 8 ? "fs" + std::to_string(frequency_subsampling) : "") + (temporal_frequency_subsampling != 5 ? "tfs" + std::to_string(temporal_frequency_subsampling) : "") +
        "fs" + std::to_string(frequency_subsampling) + "tfs" + std::to_string(temporal_frequency_subsampling) +
            "_" + KeyframeMode_STR(keyframe_mode) + "_" + EncodingMode_STR(encoding_mode);
}

} // namespace volcanite
