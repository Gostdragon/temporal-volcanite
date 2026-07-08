#  Copyright (C) 2024, Max Piochowiak, Karlsruhe Institute of Technology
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
#  along with this program.  If not, see <https:#www.gnu.org/licenses/>.

cmake_minimum_required(VERSION 3.16)
project(volcanite-renderer VERSION 0.6.0 DESCRIPTION "Volcanite Renderer Compression" LANGUAGES CXX)

# set all sources and headers
set(VOLCANITE_CORE_HEADERS
        include/volcanite/CSGVPathUtils.hpp
        include/volcanite/VolcaniteArgs.hpp
        include/volcanite/StratifiedPixelSequence.hpp
        data/shader/cpp_glsl_include/csgv_constants.incl
        include/volcanite/eval/CSGVBenchmarkPass.hpp
        include/volcanite/eval/EvaluationLogExport.hpp
        include/volcanite/util/args_and_csgv_provider.hpp
        include/volcanite/util/segmentation_volume_synthesis.hpp
)

set(VOLCANITE_CORE_SOURCES
        src/eval/CSGVBenchmarkPass.cpp
        src/eval/EvaluationLogExport.cpp
        src/util/args_and_csgv_provider.cpp
        src/util/segmentation_volume_synthesis.cpp
)

set(VOLCANITE_RENDERER_HEADERS
        include/volcanite/renderer/CompressedSegmentationVolumeRenderer.hpp
        include/volcanite/renderer/CompressedSegmentationVolumeBrickViewer.hpp
        include/volcanite/renderer/PassCompSegVolRender.hpp
)

set(VOLCANITE_RENDERER_SOURCES
        src/renderer/CompressedSegmentationVolumeRenderer.cpp
        src/renderer/CompressedSegmentationVolumeBrickViewer.cpp
        src/renderer/PassCompSegVolRender.cpp
)

set(VOLCANITE_COMRPESSION_HEADERS
        include/volcanite/compression/VolumeCompressionBase.hpp
        include/volcanite/compression/encoder/CSGVBrickEncoder.hpp
        include/volcanite/compression/encoder/CSGVSerialBrickEncoder.hpp
        include/volcanite/compression/encoder/NibbleEncoder.hpp
        include/volcanite/compression/encoder/TemporalEncoder.hpp
        include/volcanite/compression/encoder/RangeANSEncoder.hpp
        include/volcanite/compression/encoder/WaveletMatrixEncoder.hpp
        include/volcanite/compression/CompressedSegmentationVolume.hpp
        include/volcanite/compression/CompSegVolHandler.hpp
        include/volcanite/compression/CSGVChunkMerger.hpp
        include/volcanite/compression/CSGVDatabase.hpp
        include/volcanite/compression/pack_nibble.hpp
        include/volcanite/compression/pack_byte.hpp
        include/volcanite/compression/pack_rans_nibble.hpp
        include/volcanite/compression/pack_rans_byte.hpp
        include/volcanite/compression/CSGVAttributeExtractor.hpp
        include/volcanite/compression/pack_wavelet_matrix.hpp
        include/volcanite/compression/wavelet_tree/bit_reversal_permutation.hpp
        include/volcanite/compression/wavelet_tree/BitVector.hpp
        include/volcanite/compression/wavelet_tree/HuffmanWaveletMatrix.hpp
        include/volcanite/compression/wavelet_tree/WaveletMatrix.hpp
        include/volcanite/compression/wavelet_tree/WaveletMatrixBase.hpp
)

set(VOLCANITE_COMRPESSION_SOURCES
        src/compression/encoder/CSGVBrickEncoder.cpp
        src/compression/encoder/CSGVSerialBrickEncoder.cpp
        src/compression/encoder/NibbleEncoder.cpp
        src/compression/encoder/TemporalEncoder.cpp
        src/compression/encoder/RangeANSEncoder.cpp
        src/compression/encoder/WaveletMatrixEncoder.cpp
        src/compression/CompressedSegmentationVolume.cpp
        src/compression/CompressedSegmentationVolumeStats.cpp
        src/compression/CompressedSegmentationVolumeParallel.cpp
        src/compression/CSGVDatabase.cpp
        src/compression/pack_nibble.cpp
        src/compression/pack_byte.cpp
        src/compression/pack_rans_nibble.cpp
        src/compression/pack_rans_byte.cpp
        src/compression/pack_wavelet_matrix.cpp
        src/compression/wavelet_tree/prefix_counting.cpp
        src/compression/wavelet_tree/HuffmanWaveletMatrix.cpp
        src/compression/wavelet_tree/WaveletMatrix.cpp
)

makeVolcaniteLibrary(volcanite_core ${VOLCANITE_CORE_HEADERS} ${VOLCANITE_CORE_SOURCES})
makeVolcaniteLibrary(volcanite_renderer ${VOLCANITE_RENDERER_HEADERS} ${VOLCANITE_RENDERER_SOURCES})
makeVolcaniteLibrary(volcanite_compression ${VOLCANITE_COMRPESSION_HEADERS} ${VOLCANITE_COMRPESSION_SOURCES})

# add data/ folder as target_property to install() by each project
set_target_properties(volcanite_core PROPERTIES INTERFACE_DATA_DIR ${CMAKE_CURRENT_SOURCE_DIR}/data)
set_target_properties(volcanite_renderer PROPERTIES INTERFACE_DATA_DIR ${CMAKE_CURRENT_SOURCE_DIR}/data)
set_target_properties(volcanite_compression PROPERTIES INTERFACE_DATA_DIR ${CMAKE_CURRENT_SOURCE_DIR}/data)

makeVolcaniteExecutable(volcanite)
installVolcaniteExecutable(volcanite)

# development executables:
makeVolcaniteExecutable(csgv_benchmark)
makeVolcaniteExecutable(csgv_brick_viewer)

