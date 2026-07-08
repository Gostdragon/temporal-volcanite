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

#include "volcanite/util/args_and_csgv_provider.hpp"
#include "volcanite/compression/CSGVDatabase.hpp"
#include "volcanite/compression/CSGVAttributeExtractor.hpp"
#include "volcanite/compression/CompressedSegmentationVolume.hpp"
#include "volcanite/CSGVPathUtils.hpp"
#include "volcanite/compression/CompSegVolHandler.hpp"
#include "volcanite/eval/EvaluationLogExport.hpp"

#include "vvv/util/Logger.hpp"
#include "vvv/util/detect_debugger.hpp"

#include <string>

namespace volcanite {

int volcanite_provide_args_and_csgv(VolcaniteArgs &args,
                                    std::shared_ptr<CompressedSegmentationVolume> &compressedSegmentationVolume,
                                    std::shared_ptr<CSGVDatabase> &csgvDatabase,
                                    int argc, char *argv[]) {

    compressedSegmentationVolume = nullptr;
    csgvDatabase = nullptr;

    // parse command line arguments
    {
        auto _args = VolcaniteArgs::parseArguments(argc, argv);
        if (!_args.has_value()) {
            Logger(Error) << "Exiting because of invalid arguments. See volcanite --help for available commands.";
            return RET_INVALID_ARG;
        }
        args = _args.value();
        if (args.print_eval_keys) {
            Logger(Info) << "Available evaluation log keys (used with --eval-log):";
            const auto keys = EvaluationLogExport::get_all_evaluation_keys();
            for (const auto &key : keys) {
                Logger(Info) << " " << key;
            }
            return RET_SUCCESS;
        }
    }

    if (debuggerIsAttached() || args.verbose)
        Logger::s_minLevel = Debug;
    else
        Logger::s_minLevel = Info;

    // if we have to compress the input file (.vti/.raw/.hdf5..) we do it here
    if (args.performCompression()) {
        glm::uvec3 max_chunk_id = glm::uvec3(args.chunk_files[0], args.chunk_files[1], args.chunk_files[2]);
        if (!args.verbose) {
            Logger(Info) << "compressing segmentation volume " << args.input_file
                         << (args.chunked ? " with max. chunks " + str(max_chunk_id) : "");
        }

        std::string complete_csgv_path = {};
        bool use_temporary_output_file = args.compress_export_file.empty();
        // if no output file is specified, we try to export the .csgv file to the location of the input file
        if (!use_temporary_output_file) {
            complete_csgv_path = args.compress_export_file;
        } else if (!args.input_file.starts_with(CSGV_SYNTH_PREFIX_STR)) {
            std::string potential_path = (args.temporal_compression ? formatTemporalFilePath(stripFileExtension(args.input_file), args.temp_frames) : stripFileExtension(args.input_file)) + ".csgv";
            // this only works if the input path is not a formatted chunked input path,
            if (!args.chunked && !std::filesystem::exists(potential_path)) {
                std::ofstream file;
                file.open(potential_path);
                if (file.is_open()) {
                    file.close();
                    std::filesystem::remove(potential_path);
                    complete_csgv_path = potential_path;
                    use_temporary_output_file = false;
                }
            }
        }

        // otherwise, we just use a tmp file
        if (use_temporary_output_file) {
            if (args.working_dir.empty())
                args.working_dir = std::filesystem::temp_directory_path() / "volcanite";
            create_directory(args.working_dir);
            complete_csgv_path = (args.working_dir / "tmp.csgv").string();
            if (std::filesystem::exists(complete_csgv_path))
                std::filesystem::remove(complete_csgv_path);
        }

        if (!args.label_remapping && !args.attribute_database.empty()) {
            Logger(Error) << "Attribute database can not be used without label remapping. Aborting.";
            return RET_INVALID_ARG;
        }

        // we open a precomputed csgv database for this volume if it exists or create it otherwise
        std::shared_ptr<std::unordered_map<uint32_t, uint32_t>> label_remapping = nullptr;
        csgvDatabase = std::make_shared<CSGVDatabase>();
        if (args.label_remapping) {
            std::string database_path = (args.temporal_compression ? (stripFileExtension(complete_csgv_path) + "_f" + std::to_string(args.temp_frames)) : stripFileExtension(complete_csgv_path)) + "_csgv.db3";
            if (use_temporary_output_file && std::filesystem::exists(database_path))
                std::filesystem::remove(database_path);

            MiniTimer t;
            Logger(Info) << "Initializing attribute database " << database_path;
            csgvDatabase->importOrProcessChunkedVolume(args.input_file, database_path,
                                                       args.attribute_database, args.attribute_table,
                                                       args.attribute_label, args.attribute_csv_separator,
                                                       args.chunked, max_chunk_id, args.temporal_compression, args.temp_frames);
            // obtain the label re-mapping from the database
            label_remapping = csgvDatabase->getLabelRemapping();
            if (args.verbose)
                Logger(Info) << "  finished in " << t.elapsed() << " seconds";
        } else {
            csgvDatabase->createDummy();
        }

        CompSegVolHandler::CSGVCompressionConfig cfg = {.brick_dim = args.brick_size,
                                                        .encoding_mode = args.encoding_mode,
                                                        .keyframe_mode = args.keyframe_mode,
                                                        .op_mask = args.operation_mask,
                                                        .random_access = args.random_access,
                                                        .temporal_compression = args.temporal_compression,
                                                        .temp_frames = args.temp_frames,
                                                        .temporal_freq_subsampling = args.temporal_freq_subsampling,
                                                        .label_remapping = label_remapping,
                                                        .cpu_threads = args.threads,
                                                        // this could be args.stream_lod but exported volumes should never have a separated detail.
                                                        // detail separation will be performed right before rendering (after file import):
                                                        .use_detail_separation = false,
                                                        .force_recompute = !args.chunked,
                                                        .chunked_input_data = args.chunked,
                                                        .max_file_index = max_chunk_id,
                                                        .freq_subsampling = args.freq_subsampling,
                                                        .frequency_table = args.frequency_table,
                                                        .run_tests = args.run_tests,
                                                        .export_stats_per_chunk = !args.brickstats_file.empty() && args.chunked,
                                                        .verbose = args.verbose,
                                                        .export_operations_path = args.export_operations_path,
                                                        .export_keyframe_ratios_path = args.export_keyframe_ratios_path};

        if (cfg.temporal_compression)
            compressedSegmentationVolume = CompSegVolHandler().createTemporalCompressedSegmentationVolume(args.input_file,
                                                                                                          complete_csgv_path, cfg);
        else
            compressedSegmentationVolume = CompSegVolHandler().createCompressedSegmentationVolume(args.input_file,
                                                                                                  complete_csgv_path, cfg);

        if (use_temporary_output_file) {
            if (std::filesystem::exists(complete_csgv_path))
                std::filesystem::remove(complete_csgv_path);
        }

        // if no config file was specified, use a config file at the export or import location if it exists
        if (args.rendering_configs.empty() && !use_temporary_output_file) {
            std::string config_path = stripFileExtension(complete_csgv_path) + ".vcfg";
            if (std::filesystem::exists(config_path))
                args.rendering_configs = {config_path};
            else {
                config_path = stripFileExtension(args.input_file) + ".vcfg";
                if (std::filesystem::exists(config_path))
                    args.rendering_configs = {config_path};
            }
        }
    }
    // otherwise, we load a previously compressed volume
    else {
        compressedSegmentationVolume = std::make_shared<CompressedSegmentationVolume>();
        if (!compressedSegmentationVolume->importFromFile(args.input_file, args.verbose)) {
            Logger(Error) << "could not load Compressed Segmentation Volume. Aborting.";
            return RET_COMPR_ERROR;
        }

        // try to load a precomputed database
        csgvDatabase = std::make_shared<CSGVDatabase>();
        // trim the temporal file name extension, so that only the time step count remains
        auto input_path = std::filesystem::path(args.input_file);
        auto input_filename = input_path.filename().string();
        std::string database_path = (compressedSegmentationVolume->isTemporalCompressed() ? (input_path.parent_path() / input_filename.substr(0, input_filename.find("_", input_filename.find("_f") + 2))).string() : stripFileExtension(args.input_file)) + "_csgv.db3";
        if (std::filesystem::exists(database_path)) {
            MiniTimer t;
            csgvDatabase->importFromSqlite(database_path);
            if (args.verbose)
                Logger(Debug) << "Imported attribute database " << database_path << " in " << t.elapsed() << " seconds";
        } else {
            csgvDatabase->createDummy();
            if (args.verbose)
                Logger(Debug) << "No attribute database " << database_path << " found. Using dummy database.";
        }

        if (args.verbose) {
            Logger(Debug) << compressedSegmentationVolume->getEncodingInfoString();
        }

        // if no config file was specified, use a previous config next to the volume input or .csgv file, if it exists
        if (args.rendering_configs.empty()) {
            std::string config_path = stripFileExtension(args.input_file) + ".vcfg";
            if (std::filesystem::exists(config_path))
                args.rendering_configs = {config_path};
        }
    }

    if (compressedSegmentationVolume == nullptr) {
        Logger(Error) << "could not create or load Compressed Segmentation Volume. Aborting.";
        return RET_COMPR_ERROR;
    }

    if (compressedSegmentationVolume->getMaxLabelInVolume() == INVALID) {
        Logger(Error) << "Max label in Compressed Segmentation Volume is: " << compressedSegmentationVolume->getMaxLabelInVolume() << " but only " << INVALID - 1u << " Labels are allowed. Recompute Labels or reduce the label count in the volume.";
        return RET_INVALID_ARG;
    }

    // optionally, add additional attributes from the attribute extraction
    if (args.compute_attributes) {
        if (!compressedSegmentationVolume->hasContiguousLabels())
            throw std::runtime_error("Compressed Segmentation Volume must have contiguous labels. Compress with --relabel or -a.");
        if (args.temporal_compression)
            throw std::invalid_argument("Currently no attribute computation with temporal volumes. Compress and compute attributes for each time step individualy");

        if (csgvDatabase->isDummy()) {
            // convert dummy db to an sql db to insert extracted attributes
            csgvDatabase->updateDummyMinMax(*compressedSegmentationVolume);
            csgvDatabase->createDBfromDummyDB(stripFileExtension(args.input_file) + "_csgv.db3", *compressedSegmentationVolume);
        }

        Logger(Debug, true) << "Computing attributes from CSGV..";
        MiniTimer t;

        CSGVAttributeExtractor csgvAttributeExtractor(compressedSegmentationVolume);
        csgvDatabase->addAttributesIfNotExist(&csgvAttributeExtractor);

        // (optionally), export the connectivity information, i.e. which labels are neighboring each other in the volume
        // TODO: create a command line argument for connectivity .csv export
        // csgvAttributeExtractor.exportNeighborsPerLabel(stripFileExtension(args.input_file) + "_connectivity.csv");

        Logger(Debug) << "Computing attributes from CSGV. Finished in " << t.elapsed() << " seconds.";
    }

    return RET_SUCCESS;
}

} // namespace volcanite
