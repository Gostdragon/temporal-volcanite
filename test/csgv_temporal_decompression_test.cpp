//  Copyright (C) 2024, Max Piochowiak and Fabian Schiekel Karlsruhe Institute of Technology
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

#define HEADLESS

#include "shaderc/third_party/spirv-tools/include/spirv-tools/libspirv.h"
#include "volcanite/compression/CompressedSegmentationVolume.hpp"
#include "volcanite/util/segmentation_volume_synthesis.hpp"
#include "vvv/volren/Volume.hpp"

#include "glm/ext.hpp"
#include "volcanite/VolcaniteArgs.hpp"
#include "volcanite/eval/CSGVBenchmarkPass.hpp"
#include "volcanite/renderer/CompressedSegmentationVolumeRenderer.hpp"
#include <string>

using namespace volcanite;
using namespace vvv;

constexpr int RET_SUCCESS = 0;
constexpr int RET_INVALID_ARG = 1;
constexpr int RET_COMPR_ERROR = 3;
constexpr int RET_RENDER_ERROR = 4;
constexpr int RET_EXPORT_ERROR = 5;

constexpr int FREQ_SUBSAMPLING = 2;

struct DECOMPRESSION_TEST_CONFIGS {
    glm::uvec3 volumeDim;
    uint32_t frameCount;
    uint32_t op_mask;
    EncodingMode encoding_mode;
    uint32_t temp_freq_subsampling = 1;
};

int main() {
    // initialize data paths to shaders
    vvv::Paths::initPaths(DATA_DIRS);
    std::vector<DECOMPRESSION_TEST_CONFIGS> testConfig = {
        {{16, 32, 31}, 1, OP_ALL_WITHOUT_TEMPORAL, TEMPORAL_NIBBLE_ENC},
        {{16, 32, 31}, 5, OP_ALL_WITHOUT_TEMPORAL, TEMPORAL_NIBBLE_ENC, 2},
        {{128, 256, 250}, 2, OP_ALL_WITHOUT_TEMPORAL, TEMPORAL_NIBBLE_ENC},

        {{16, 32, 31}, 2, OP_ALL_WITHOUT_TEMPORAL, TEMPORAL_BYTE_ENC, 1},
        {{128, 256, 250}, 2, OP_ALL_WITHOUT_TEMPORAL, TEMPORAL_BYTE_ENC, 1},

        {{16, 32, 31}, 2, OP_ALL, TEMPORAL_BYTE_ENC, 1},
        {{128, 256, 250}, 2, OP_ALL, TEMPORAL_BYTE_ENC, 1},
        {{128, 256, 250}, 5, OP_ALL, TEMPORAL_BYTE_ENC, 2},
    };

    for (auto &config : testConfig) {
        // create compressed segmentation volume
        std::shared_ptr<CompressedSegmentationVolume> csgv = std::make_shared<CompressedSegmentationVolume>();
        csgv->setCompressionOptions({.brick_size = 32, .encoding_mode = NIBBLE_ENC, .op_mask = OP_ALL, .random_access = false, .temporal_compression = false});
        std::shared_ptr<volcanite::CSGVDatabase> csgvDatabase = std::make_shared<volcanite::CSGVDatabase>();
        csgvDatabase->createDummy();

        auto rans_table_size = config.encoding_mode == TEMPORAL_NIBBLE_ENC ? RANS_ALPHABET_SIZE : RANS_ALPHABET_SIZE_BYTE;

        size_t freq[rans_table_size * 2u];
        size_t temporal_freq[rans_table_size * 2u];
        for (int i = 0; i < rans_table_size * 2u; i++) {
            freq[i] = 0ul;
            temporal_freq[i] = 0ul;
        }

        Logger(Info) << "";
        Logger(Info) << "-------------------------------------------------------------";
        Logger(Info) << "Decompression test with volume dim " << glm::to_string(config.volumeDim) << " and frame count " << config.frameCount;

        std::shared_ptr<Volume<uint32_t>> volume[2] = {nullptr, nullptr};
        for (int frame = 0; frame < config.frameCount; frame++) {
            if (frame == 0) {
                csgv->setCompressionOptions({.brick_size = 32, .encoding_mode = NIBBLE_ENC, .op_mask = config.op_mask, .random_access = false, .temporal_compression = config.encoding_mode == TEMPORAL_NIBBLE_ENC ? false : true});
                for (uint32_t freq_sub_frame = 0; freq_sub_frame < config.frameCount; freq_sub_frame += config.temp_freq_subsampling) {
                    volume[freq_sub_frame % 2u] = createDummyTemporalSegmentationVolume({.dim = config.volumeDim, .seed = 0xABCDE12345, .frame_count = config.frameCount}, freq_sub_frame);
                    if (!csgv->isKeyFrame(freq_sub_frame) && config.encoding_mode == TEMPORAL_BYTE_TEMPORAL_RANS_ENC) {
                        volume[1u - (freq_sub_frame % 2u)] = createDummyTemporalSegmentationVolume({.dim = config.volumeDim, .seed = 0xABCDE12345, .frame_count = config.frameCount}, freq_sub_frame - 1u);
                        csgv->compressForFrequencyTable(volume[freq_sub_frame % 2u]->data(), config.volumeDim, temporal_freq, FREQ_SUBSAMPLING, true, volume[1 - (freq_sub_frame % 2u)]->dataConst(), false, freq_sub_frame, rans_table_size);

                    } else {
                        if (!csgv->isKeyFrame(freq_sub_frame))
                            volume[1u - (freq_sub_frame % 2u)] = createDummyTemporalSegmentationVolume({.dim = config.volumeDim, .seed = 0xABCDE12345, .frame_count = config.frameCount}, freq_sub_frame - 1u);
                        csgv->compressForFrequencyTable(volume[freq_sub_frame % 2u]->data(), config.volumeDim, freq, FREQ_SUBSAMPLING, true, volume[1 - (freq_sub_frame % 2u)]->dataConst(), false, freq_sub_frame, rans_table_size);
                    }
                }

                if (FREQ_SUBSAMPLING > 1 || config.temp_freq_subsampling > 1) {
                    csgv->accountForZeroFrequencies(freq, true, rans_table_size);
                    if (config.encoding_mode == TEMPORAL_BYTE_TEMPORAL_RANS_ENC)
                        csgv->accountForZeroFrequencies(temporal_freq, true, rans_table_size, true);
                }
            } else {
                // create dummy segmentation volume
                volume[frame % 2u] = createDummyTemporalSegmentationVolume({.dim = config.volumeDim, .seed = 0xABCDE12345, .frame_count = config.frameCount}, frame);
            }

            // compress the volume
            if (frame == 0) {
                volume[frame % 2u] = createDummyTemporalSegmentationVolume({.dim = config.volumeDim, .seed = 0xABCDE12345, .frame_count = config.frameCount}, 0);
                csgv->setCPUThreadCount(std::thread::hardware_concurrency());
                csgv->setCompressionOptions({.brick_size = 32, .encoding_mode = config.encoding_mode, .op_mask = config.op_mask, .random_access = false, .temporal_compression = true, .code_frequencies = freq, .detail_code_frequencies = (freq + rans_table_size), .temporal_code_frequencies = freq, .temporal_detail_code_frequencies = (freq + rans_table_size)});
                csgv->compress(volume[frame % 2u]->dataConst(), config.volumeDim, false, true);
            } else
                csgv->compressAndAppendFrame(volume[frame % 2u]->dataConst(), volume[1u - (frame % 2u)]->dataConst(), config.volumeDim, frame, false);

            if (!csgv->verifyTemporalCompression())
                return RET_COMPR_ERROR;
        }

        // decompress the volume
        const auto decompressed_volume_export_path_base = std::filesystem::temp_directory_path() / "volcanite/render_test";
        if (!std::filesystem::exists(decompressed_volume_export_path_base))
            std::filesystem::create_directories(decompressed_volume_export_path_base);
        else {
            std::filesystem::remove_all(decompressed_volume_export_path_base);
            std::filesystem::create_directories(decompressed_volume_export_path_base);
        }

        const auto decompressed_volume_export_path = decompressed_volume_export_path_base / "decompressed_test_volume.hdf5";
        const auto decompressed_volume_export_format_path = decompressed_volume_export_path_base / "decompressed_test_volume.hdf5";
        const auto decompressed_volume_export_csgv_path = decompressed_volume_export_path_base / "decompressed_test_volume.csgv";
        CompSegVolHandler::decompressTemporalCompressedSegmentationVolume(csgv, decompressed_volume_export_path.string());
        csgv->exportToFile(decompressed_volume_export_csgv_path.string());

        // recompress the previous decompressed volume
        std::shared_ptr<CompressedSegmentationVolume> csgv_recompressed = nullptr;
        CompSegVolHandler::CSGVCompressionConfig cfg = {.brick_dim = 32,
                                                        .encoding_mode = config.encoding_mode,
                                                        .op_mask = config.op_mask,
                                                        .random_access = false,
                                                        .temporal_compression = true,
                                                        .temp_frames = config.frameCount,
                                                        .temporal_freq_subsampling = config.temp_freq_subsampling,
                                                        .freq_subsampling = FREQ_SUBSAMPLING,
                                                        .verbose = true};

        csgv_recompressed = CompSegVolHandler().createTemporalCompressedSegmentationVolume(decompressed_volume_export_format_path.string(), decompressed_volume_export_csgv_path.string(), cfg);
        auto *prev_bricks = new std::vector<std::vector<uint32_t> *>();
        auto *prev_bricks_recompressed = new std::vector<std::vector<uint32_t> *>();

        prev_bricks->reserve(csgv->getBrickIndexCount());
        prev_bricks_recompressed->reserve(csgv->getBrickIndexCount());

        uint32_t value = glm::bitfieldInsert(INVALID, 1u, 31, 1);
        auto brick_size = static_cast<size_t>(std::floor(csgv->getBrickSize() * csgv->getBrickSize() * csgv->getBrickSize() * 8.f / 7.f));
        for (size_t i = 0; i < csgv->getBrickIndexCount(); i++) {
            prev_bricks->push_back(new std::vector<uint32_t>(brick_size, value));
            prev_bricks_recompressed->push_back(new std::vector<uint32_t>(brick_size, value));
        }

        for (int frame = 0; frame < config.frameCount; frame++) {
            auto csgv_data = csgv->decompress(prev_bricks, frame);
            auto csgv_recompressed_data = csgv_recompressed->decompress(prev_bricks_recompressed, frame);

            for (uint32_t z = 0; z < config.volumeDim.z; z++) {
                for (uint32_t y = 0; y < config.volumeDim.y; y++) {
                    for (uint32_t x = 0; x < config.volumeDim.x; x++) {
                        if (csgv_data->data()[voxel_pos2idx({x, y, z}, config.volumeDim)] != csgv_recompressed_data->data()[voxel_pos2idx({x, y, z}, config.volumeDim)]) {
                            Logger(Error) << "Decompression test failed. Decompressed volume is different to original volume. Exp " << csgv_data->data()[voxel_pos2idx({x, y, z}, config.volumeDim)] << " but got recompressed value " << csgv_recompressed_data->data()[voxel_pos2idx({x, y, z}, config.volumeDim)] << " for brick " << str(glm::uvec3{x, y, z});
                            return RET_COMPR_ERROR;
                        }
                    }
                }
            }
        }
        Logger(Info) << "Decompression test with volume dim " << glm::to_string(config.volumeDim) << " and frame count " << config.frameCount << " was successful";
        Logger(Info) << "-------------------------------------------------------------";
        Logger(Info) << "";
        // cleanup previously compressed/decompressed data
        std::filesystem::remove_all(decompressed_volume_export_path_base);

        for (auto *brick : *prev_bricks)
            delete brick;
        delete prev_bricks;

        for (auto *brick : *prev_bricks_recompressed)
            delete brick;
        delete prev_bricks_recompressed;
    }

    return RET_SUCCESS;
}
