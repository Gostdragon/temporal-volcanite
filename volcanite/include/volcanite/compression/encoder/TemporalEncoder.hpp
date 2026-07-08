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

#include "volcanite/compression/encoder/CSGVBrickEncoder.hpp"
#include "volcanite/compression/pack_rans_byte.hpp"

namespace volcanite {

class TemporalEncoder : public CSGVBrickEncoder {

  public:
    TemporalEncoder(const uint32_t brick_size, const EncodingMode encoding_mode, const uint32_t op_mask = OP_ALL, const KeyframeMode keyframe_mode = NO_KF)
        : CSGVBrickEncoder(brick_size, encoding_mode, op_mask), m_rans_initialized(false), m_keyframe_mode(keyframe_mode) {
        // only use DOUBLE_TABLE_RANS_ENC with Temporal Encoding
        // if (encoding_mode != SINGLE_TABLE_RANS_ENC && encoding_mode != DOUBLE_TABLE_RANS_ENC)
        //     throw std::runtime_error("Temporal Encoder must be used with SINGLE_TABLE_RANS or DOUBLE_TABLE_RANS"
        //                              " encoding mode.");
        m_rans_initialized = false;
        m_use_temporal_rans = false;
    }

    TemporalEncoder(uint32_t brick_size, EncodingMode encoding_mode, uint32_t op_mask,
                    const uint32_t code_frequencies[RANS_ALPHABET_SIZE_BYTE], const uint32_t detail_code_frequencies[RANS_ALPHABET_SIZE_BYTE], const KeyframeMode keyframe_mode = NO_KF)
        : CSGVBrickEncoder(brick_size, encoding_mode, op_mask), m_keyframe_mode(keyframe_mode) {
        // only use DOUBLE_TABLE_RANS_ENC with Temporal Encoding
        // if (encoding_mode != SINGLE_TABLE_RANS_ENC && encoding_mode != DOUBLE_TABLE_RANS_ENC)
        //     throw std::runtime_error("NibbleEncoder must be used with SINGLE_TABLE_RANS or DOUBLE_TABLE_RANS"
        //                              " encoding mode.");

        m_rans.recomputeFrequencyTables(code_frequencies);

        if (detail_code_frequencies == nullptr)
            throw std::runtime_error("Detail code frequencies must be given if using double table rANS encoding!");
        m_detail_rans.recomputeFrequencyTables(detail_code_frequencies);

        m_rans_initialized = true;
        m_use_temporal_rans = false;
    }

    TemporalEncoder(uint32_t brick_size, EncodingMode encoding_mode, uint32_t op_mask,
                    const uint32_t code_frequencies[RANS_ALPHABET_SIZE_BYTE], const uint32_t detail_code_frequencies[RANS_ALPHABET_SIZE_BYTE],
                    const uint32_t temporal_code_frequencies[RANS_ALPHABET_SIZE_BYTE], const uint32_t temporal_detail_code_frequencies[RANS_ALPHABET_SIZE_BYTE], const KeyframeMode keyframe_mode = NO_KF)
        : CSGVBrickEncoder(brick_size, encoding_mode, op_mask), m_keyframe_mode(keyframe_mode) {
        // only use DOUBLE_TABLE_RANS_ENC with Temporal Encoding
        // if (encoding_mode != SINGLE_TABLE_RANS_ENC && encoding_mode != DOUBLE_TABLE_RANS_ENC)
        //     throw std::runtime_error("NibbleEncoder must be used with SINGLE_TABLE_RANS or DOUBLE_TABLE_RANS"
        //                              " encoding mode.");

        m_rans.recomputeFrequencyTables(code_frequencies);
        m_temporal_rans.recomputeFrequencyTables(temporal_code_frequencies);

        if (detail_code_frequencies == nullptr)
            throw std::runtime_error("Detail code frequencies must be given if using double table rANS encoding!");
        m_detail_rans.recomputeFrequencyTables(detail_code_frequencies);
        m_temporal_detail_rans.recomputeFrequencyTables(temporal_detail_code_frequencies);

        m_use_temporal_rans = true;
        m_rans_initialized = true;
    }

    // SERIAL ENCODING -------------------------------------------------------------------------------------------------
    /// Encodes a single brick from given start with size brick_size in the volume to the out vector.
    /// @param volume the labeled voxel volume to encode.
    /// @param out must have enough space reserved for adding all elements.
    /// @param start the start position of the brick. Should be a multiple of the configured brick size.
    /// @param volume_dim the volume size in voxels in each dimension
    /// @param temporal_compression true, if the volume is temporal (encode Brick is only called for the first brick of a temporal volume)
    /// @return number of uint32_t elements written to out.
    [[nodiscard]] virtual uint32_t encodeBrick(const std::vector<uint32_t> &volume, std::vector<uint32_t> &out,
                                               glm::uvec3 start, glm::uvec3 volume_dim, const bool temporal_compression) const override;

    /// Decompresses a single brick.
    /// @param brick_encoding pointer to the contiguous memory region of the brick encoding .
    /// @param brick_encoding_length length of the brick encoding memory region in number of uint32 elements.
    /// @param output_brick is an uint32_t array of the decoded brick. It always has to have brick_size^3 elements.
    /// @param valid_brick_size is used to clamp used voxels for border bricks. Values outside are undefined.
    /// @param inv_lod the LOD until which to decompress, or rather, the decompression iterations. 0 is the coarsest and log2(brick_size) is the original / finest level.
    /// @param prev_brick the decompressed previous brick of the current brick. For temporal decompression.
    /// @param temporal_compressed true, if the volume is temporal compressed
    virtual void decodeBrick(const uint32_t *brick_encoding, uint32_t brick_encoding_length,
                             const uint32_t *brick_detail_encoding, const uint32_t brick_detail_encoding_length,
                             uint32_t *output_brick, glm::uvec3 valid_brick_size, int inv_lod,
                             std::vector<uint32_t> *prev_brick, bool temporal_compressed, const uint32_t frame, const uint32_t brick_idx) const override {
        temporalDecodeBrick(brick_encoding, brick_encoding_length, brick_detail_encoding, brick_detail_encoding_length, output_brick, valid_brick_size, inv_lod, prev_brick, temporal_compressed, frame, brick_idx);
    };

    /// Decompresses a single brick.
    /// @param brick_encoding pointer to the contiguous memory region of the brick encoding .
    /// @param brick_encoding_length length of the brick encoding memory region in number of uint32 elements.
    /// @param output_brick is an uint32_t array of the decoded brick. It always has to have brick_size^3 elements.
    /// @param valid_brick_size is used to clamp used voxels for border bricks. Values outside are undefined.
    /// @param inv_lod the LOD until which to decompress, or rather, the decompression iterations. 0 is the coarsest and log2(brick_size) is the original / finest level.
    /// @param prev_brick the decompressed previous brick of the current brick. For temporal decompression.
    /// @param temporal_compressed true, if the volume is temporal compressed
    void temporalDecodeBrick(const uint32_t *brick_encoding, const uint32_t brick_encoding_length,
                             const uint32_t *brick_detail_encoding, const uint32_t brick_detail_encoding_length,
                             uint32_t *output_brick, glm::uvec3 valid_brick_size, int inv_lod,
                             std::vector<uint32_t> *prev_brick, bool temporal_compressed, const uint32_t frame, const uint32_t brick_idx) const override;

    /// Appends the next time slice of a time series dataset to the existing encoding.
    /// @param volume the labeled voxel volume to encode.
    /// @param out must have enough space reserved for adding all elements.
    /// @param prev_volume the previous uncompressed labeled voxel volume. Just the labels from the previous time step
    /// @return number of uint32_t elements written to out.
    uint32_t temporalEncodeBrick(const std::vector<uint32_t> &volume, const std::vector<uint32_t> &prev_volume, std::vector<uint32_t> &out, glm::uvec3 start, glm::uvec3 volume_dim, glm::uvec4 &current_frequency_count, const uint32_t frame) const override;

    /// Decompresses a single brick and return the decompressed operation stream.
    /// @param brick_encoding pointer to the contiguous memory region of the brick encoding .
    /// @param brick_encoding_length length of the brick encoding memory region in number of uint32 elements.
    /// @param output_brick is an uint32_t array of the decoded operations stream of the brick. It always has to have brick_size^3 elements.
    /// @param valid_brick_size is used to clamp used voxels for border bricks. Values outside are undefined.
    /// @param inv_lod the LOD until which to decompress, or rather, the decompression iterations. 0 is the coarsest and log2(brick_size) is the original / finest level.
    /// @param prev_brick the decompressed previous brick. For temporal decompression.
    /// @param temporal_compressed true, if the volume is temporal compressed
    void decodeOperationsBrick (const uint32_t *brick_encoding, const uint32_t brick_encoding_length,
                     const uint32_t *brick_detail_encoding, const uint32_t brick_detail_encoding_length,
                     uint32_t *output_brick, glm::uvec3 valid_brick_size, int inv_lod, uint32_t frame) const override;

    uint32_t getPreviousKeyFrame(const uint32_t current_frame) const override;

    /// Cheks if the given frame is a keyframe.
    /// @return if current time step is keyframe
    bool isKeyFrame(const uint32_t frame) const override;

    /// Calculates weather a time step is a keyframe and therefore does not use temporal operations for compression.
    /// @return if current time step is keyframe
    bool isNewKeyFrame(const uint32_t frame, const bool is_finest_lod, glm::uvec4 current_frequencies) override;

    void copyBrickTemporal(uint32_t *output_brick, std::vector<uint32_t> *prev_brick, uint32_t curr_brick_start, uint32_t curr_lod, uint32_t target_lod, uint32_t curr_lod_width, uint32_t curr_index_step, uint32_t i, uint32_t frame, bool is_temporal_stop_bit = true, uint32_t non_temporal_stop_value = INVALID) const;

    void setFrequencyRatios(const glm::uvec4 absoluten_keyframe_freq, const glm::uvec4 absoluten_non_keyframe_freq) override {
        m_absolute_keyframe_frequency_count = absoluten_keyframe_freq;
        m_frequency_ratios[0] = static_cast<float>(m_absolute_keyframe_frequency_count[KEYFRAME_FINEST]) / (m_absolute_keyframe_frequency_count[KEYFRAME_COARSE] +  m_absolute_keyframe_frequency_count[KEYFRAME_FINEST]);
        m_frequency_ratios[1] = static_cast<float>(m_absolute_keyframe_frequency_count[NON_KEYFRAME_FINEST]) / (m_absolute_keyframe_frequency_count[NON_KEYFRAME_COARSE] +  m_absolute_keyframe_frequency_count[NON_KEYFRAME_FINEST]);

        m_absolute_non_keyframe_frequency_count = absoluten_non_keyframe_freq;
        m_frequency_ratios[2] = static_cast<float>(m_absolute_non_keyframe_frequency_count[KEYFRAME_FINEST]) / (m_absolute_non_keyframe_frequency_count[KEYFRAME_COARSE] + m_absolute_non_keyframe_frequency_count[KEYFRAME_FINEST]);
        m_frequency_ratios[3] = static_cast<float>(m_absolute_non_keyframe_frequency_count[NON_KEYFRAME_FINEST]) / (m_absolute_non_keyframe_frequency_count[NON_KEYFRAME_COARSE] + m_absolute_non_keyframe_frequency_count[NON_KEYFRAME_FINEST]);
    }

    /// Decompresses a single brick and return the msb bit (time step bit) for every label.
    /// @param brick_encoding pointer to the contiguous memory region of the brick encoding .
    /// @param brick_encoding_length length of the brick encoding memory region in number of uint32 elements.
    /// @param output_brick is an uint32_t array of the decoded msb bit (time step bit) for every label of the brick. It always has to have brick_size^3 elements.
    /// @param valid_brick_size is used to clamp used voxels for border bricks. Values outside are undefined.
    /// @param inv_lod the LOD until which to decompress, or rather, the decompression iterations. 0 is the coarsest and log2(brick_size) is the original / finest level.
    /// @param prev_brick the decompressed previous brick. For temporal decompression.
    /// @param temporal_compressed true, if the volume is temporal compressed
    void decodeTimeStepBitBrick (const uint32_t *brick_encoding, const uint32_t brick_encoding_length,
                     const uint32_t *brick_detail_encoding, const uint32_t brick_detail_encoding_length,
                     uint32_t *output_brick, glm::uvec3 valid_brick_size, int inv_lod,
                     std::vector<uint32_t> *prev_brick, const uint32_t frame) const override;

    // VARIABLE BIT LENGTH ENCODING ------------------------------------------------------------------------------------

    [[nodiscard]] std::vector<uint32_t> getCurrentFrequencyTable() const {
        assert(m_rans_initialized);

        std::vector<uint32_t> freq(RANS_ALPHABET_SIZE_BYTE);
        m_rans.copyCurrentFrequencyTableTo(freq.data());
        return freq;
    }

    [[nodiscard]] std::vector<uint32_t> getCurrentDetailFrequencyTable() const {
        assert(m_rans_initialized);

        // if (m_encoding_mode != DOUBLE_TABLE_RANS_ENC)
            // throw std::runtime_error("Can't get a detail frequency table from a Compressed Segmentation Volume that's not using rANS in double table mode.");
        std::vector<uint32_t> freq(RANS_ALPHABET_SIZE_BYTE);
        m_detail_rans.copyCurrentFrequencyTableTo(freq.data());
        return freq;
    }

    [[nodiscard]] std::vector<uint32_t> getCurrentTemporalFrequencyTable() const {
        assert(m_rans_initialized);
        assert(m_use_temporal_rans);

        std::vector<uint32_t> freq(RANS_ALPHABET_SIZE_BYTE);
        m_temporal_rans.copyCurrentFrequencyTableTo(freq.data());
        return freq;
    }

    [[nodiscard]] std::vector<uint32_t> getCurrentTemporalDetailFrequencyTable() const {
        assert(m_rans_initialized);
        assert(m_use_temporal_rans);

        // if (m_encoding_mode != DOUBLE_TABLE_RANS_ENC)
        // throw std::runtime_error("Can't get a detail frequency table from a Compressed Segmentation Volume that's not using rANS in double table mode.");
        std::vector<uint32_t> freq(RANS_ALPHABET_SIZE_BYTE);
        m_temporal_detail_rans.copyCurrentFrequencyTableTo(freq.data());
        return freq;
    }

    /// Computes operation frequencies and detail operation frequencies (the latter offset by 16) for the brick into the given brick_freq[32] array.
    void freqEncodeBrick(const std::vector<uint32_t> &volume, size_t *brick_freq, glm::uvec3 start,
                         glm::uvec3 volume_dim, bool detail_freq, const std::vector<uint32_t> &prev_volume, const uint32_t frame, glm::uvec4 *brick_keyframe_freq) const override;

    // FILE IMPORT AND EXPORT ------------------------------------------------------------------------------------------

    /// Exports all specialized configuration information of this encoder (e.g. frequency tables) that are not handled
    /// by the encoder base class or CompressedSegmentationVolume class.
    void exportToFile(std::ostream &out) override {
        CSGVBrickEncoder::exportToFile(out);

        auto freq_table = getCurrentFrequencyTable();
        for (int i = 0; i < RANS_ALPHABET_SIZE_BYTE; i++)
            out.write(reinterpret_cast<char *>(&freq_table[i]), sizeof(uint32_t));
        auto detail_freq_table = getCurrentDetailFrequencyTable();
        for (int i = 0; i < RANS_ALPHABET_SIZE_BYTE; i++)
            out.write(reinterpret_cast<char *>(&detail_freq_table[i]), sizeof(uint32_t));
        if (m_use_temporal_rans) {
            auto temporal_freq_table = getCurrentTemporalFrequencyTable();
            for (int i = 0; i < RANS_ALPHABET_SIZE_BYTE; i++)
                out.write(reinterpret_cast<char *>(&temporal_freq_table[i]), sizeof(uint32_t));
            auto temporal_detail_freq_table = getCurrentTemporalDetailFrequencyTable();
            for (int i = 0; i < RANS_ALPHABET_SIZE_BYTE; i++)
                out.write(reinterpret_cast<char *>(&temporal_detail_freq_table[i]), sizeof(uint32_t));
        }
    }

    /// Imports specialized configuration information from the stream.
    /// @return true on success, false otherwise.
    bool importFromFile(std::istream &in, glm::uvec2 frequency_table_size, glm::uvec2 temporal_frequency_table_size) override {
        if (!CSGVBrickEncoder::importFromFile(in, frequency_table_size, temporal_frequency_table_size))
            return false;
        if (frequency_table_size.x == 0)
            frequency_table_size = {RANS_ALPHABET_SIZE_BYTE, RANS_ALPHABET_SIZE_BYTE};
        if (temporal_frequency_table_size.x == 0)
            temporal_frequency_table_size = {RANS_ALPHABET_SIZE_BYTE, RANS_ALPHABET_SIZE_BYTE};

        uint32_t code_frequencies[frequency_table_size[0]];
        uint32_t temporal_code_frequencies[temporal_frequency_table_size[0]];
        uint32_t detail_code_frequencies[frequency_table_size[1]];
        uint32_t temporal_detail_code_frequencies[temporal_frequency_table_size[1]];
        for (int i = 0; i < frequency_table_size[0]; i++)
            in.read(reinterpret_cast<char *>(&code_frequencies[i]), sizeof(uint32_t));
        m_rans.recomputeFrequencyTables(code_frequencies);
        for (int i = 0; i < frequency_table_size[1]; i++)
            in.read(reinterpret_cast<char *>(&detail_code_frequencies[i]), sizeof(uint32_t));
        m_detail_rans.recomputeFrequencyTables(detail_code_frequencies);

        if (m_encoding_mode == TEMPORAL_BYTE_TEMPORAL_RANS_ENC) {
            for (int i = 0; i < temporal_frequency_table_size[0]; i++)
                in.read(reinterpret_cast<char *>(&temporal_code_frequencies[i]), sizeof(uint32_t));
            m_temporal_rans.recomputeFrequencyTables(temporal_code_frequencies);
            for (int i = 0; i < temporal_frequency_table_size[1]; i++)
                in.read(reinterpret_cast<char *>(&temporal_detail_code_frequencies[i]), sizeof(uint32_t));
            m_temporal_detail_rans.recomputeFrequencyTables(temporal_detail_code_frequencies);

            m_use_temporal_rans = true;
        }
        m_rans_initialized = true;
        return true;
    }

    // COMPONENT AND SHADER INTERFACE ----------------------------------------------------------------------------------

    /// returns the index of the uint32_t element in the brick encoding / header that stores the palette size.
    [[nodiscard]] uint32_t getPaletteSizeHeaderIndex() const override { return getHeaderSize() - 1u; }

    /// @returns a list of shader defines used during decoding which are passed to the shader compilation stage
    [[nodiscard]] std::vector<std::string>
    getGLSLDefines(std::function<std::span<const uint32_t>(uint32_t)> getBrickEncodingSpan,
                   uint32_t brick_idx_count) const {
        auto defines = CSGVBrickEncoder::getGLSLDefines(getBrickEncodingSpan, brick_idx_count);
        defines.emplace_back("HEADER_SIZE=" + std::to_string(getHeaderSize()));

        // build frequency table string
        std::stringstream ss;
        ss << "RANS_SYMBOL_TABLE=uvec3[" << (RANS_ALPHABET_SIZE_BYTE + 1) * (m_encoding_mode == TEMPORAL_BYTE_TEMPORAL_RANS_ENC ? 4 : 2) << "](";
        ss << m_rans.getGLSLSymbolArrayString();
        ss << ",";
        ss << m_detail_rans.getGLSLSymbolArrayString();
        if (m_encoding_mode == TEMPORAL_BYTE_TEMPORAL_RANS_ENC) {
            ss << ",";
            ss << m_temporal_rans.getGLSLSymbolArrayString();
            ss << ",";
            ss << m_temporal_detail_rans.getGLSLSymbolArrayString();
        }
        ss << ")";
        defines.push_back(ss.str());

        return defines;
    }
    // DEBUGGING AND STATISTICS ----------------------------------------------------------------------------------------

    void verifyBrickCompression(const uint32_t *brick_encoding, uint32_t brick_encoding_length,
                                const uint32_t *detail_encoding, uint32_t detail_encoding_length,
                                std::ostream &error) const override;

    /// Helper method to gather statistics for one single brick. Same as decodeBrick but also:
    /// Unpacks the encoding for the given brick at a given LOD where a value of INVALID is written to octree entries/voxels that are not encoded because a STOP label occurred in a higher level.
    /// The output_palette (if not nullptr) contains the values added by PALETTE_ADV in processed order as uvec4 {label, this_lod, voxel_in_brick_id, 0}
    void decodeBrickWithDebugEncoding(const uint32_t *brick_encoding, const uint32_t brick_encoding_length,
                                      const uint32_t *brick_detail_encoding,
                                      const uint32_t brick_detail_encoding_length,
                                      uint32_t *output_brick, uint32_t *output_encoding,
                                      std::vector<glm::uvec4> *output_palette, glm::uvec3 valid_brick_size,
                                      int inv_lod) const override;

    // GETTER ----------------------------------------------------------------------------------------------------------
    [[nodiscard]] bool areFrequencyTablesCalculated() const override {
        return m_rans_initialized;
    }

    [[nodiscard]] glm::uvec2 getFrequencyTableSize() const override {
        return {m_rans.getFrequencyTableSize(), m_detail_rans.getFrequencyTableSize()};
    }

    [[nodiscard]] glm::uvec2 getTemporalFrequencyTableSize() const override {
        assert(m_use_temporal_rans && "can't return size of temporal frequency tables because it wasn't caluclated");
        return {m_temporal_rans.getFrequencyTableSize(), m_temporal_detail_rans.getFrequencyTableSize()};
    }

    [[nodiscard]] KeyframeMode getKeyframeMode() const override { return m_keyframe_mode; }

    [[nodiscard]] std::vector<glm::uvec4> getKeyframeFrequencyCount() const override { return m_frequency_count; }
    void addKeyframeFrequencyCount(const glm::uvec4 frequencies) override { m_frequency_count.emplace_back(frequencies); }

    [[nodiscard]] const std::vector<uint32_t> getKeyframes() const override { return m_keyframes; }

    void setKeyframes(std::vector<uint32_t> kf) override { m_keyframes = kf; }

    [[nodiscard]] bool hasKeyframes() const override { return true; } //m_encoding_mode == TEMPORAL_BYTE_TEMPORAL_RANS_ENC || m_encoding_mode == TEMPORAL_BYTE_ENC; }

  protected:
    struct ReadState {
        uint32_t idxE = 0u;         // used either as 4 bit element index or byte read index for rANS
        uint32_t rans_state = 0u;   // state of the rANS decoder (not used with NibbleEncoder)
        bool in_detail_lod = false; // if we are in the finest level-of-detail (only set in rANS double table mode)
    };

    KeyframeMode m_keyframe_mode;
    enum {
        KEYFRAME_COARSE= 0,
        NON_KEYFRAME_COARSE = 1,
        KEYFRAME_FINEST = 2,
        NON_KEYFRAME_FINEST = 3,
    } KeyframeFrequencyIdx;


    // current/absolut frequency count for (non-)keyframes. [0, 1] coarser lod levels, [2, 3] finest lod level. [0, 2] non-temporal frequencies, [1, 3] temporal frequencies.
    // for non-keyframes [1, 3] should currently always be zero, because no temporal operations are allowed in non-keyframes.
    glm::uvec4 m_current_frequency_count{0};
    glm::uvec4 m_absolute_keyframe_frequency_count{0};
    glm::uvec4 m_absolute_non_keyframe_frequency_count{0};

    glm::vec4 m_frequency_ratios {0};    // ratios of temporal to total frequencies (coarser lod [0], finest lod [1]) for keyframes and (coarser lod [2], finest lod [3]) for non-keyframes
    std::vector<uint32_t> m_keyframes = {0};  // time steps, which are keyframes. Time step 0 is always a keyframe

    std::vector<glm::uvec4> m_frequency_count; // list of frequency count for each time step

    // TODO: move rANS attributes to RangeANSEncoder.hpp
    bool m_rans_initialized;
    bool m_use_temporal_rans;
    RANSByte m_rans;
    RANSByte m_detail_rans;
    RANSByte m_temporal_rans;
    RANSByte m_temporal_detail_rans;

    /// Returns the current value in the brick at the neighbor_i neighbor position of brick_pos at the decoding stage at the given lod_width.
    /// If the neighbor is not yet set in this level, the parent element of this neighbor is returned.
    /// If the neighbor would lie outside the brick, UNASSIGNED is returned.
    static uint32_t valueOfNeighbor(const std::vector<unsigned>::pointer brick, const std::vector<unsigned>::pointer parent_brick, const glm::uvec3 &brick_pos, uint32_t local_lod_i,
                                    uint32_t lod_width, uint32_t brick_size, int neighbor_i);

    static uint32_t valueOfNeighborTemporal(const std::vector<unsigned>::pointer grid, const glm::uvec3 &brick_pos, uint32_t local_lod_i,
                                uint32_t lod_width, const glm::uvec3 valid_brick_size, int neighbor_i, const uint32_t frame, const uint32_t delta = 1u);

    static uint32_t valueOfNeighbor(const MultiGridNode *grid, const MultiGridNode *parent_grid,
                                    const glm::uvec3 &brick_pos, uint32_t local_lod_i, uint32_t lod_width,
                                    uint32_t brick_size, int neighbor_i) {
        return CSGVBrickEncoder::valueOfNeighbor(grid, parent_grid, brick_pos,
                                                 local_lod_i, lod_width, brick_size, neighbor_i);
    }

    static uint32_t valueOfNeighborTemporal(const MultiGridNode *grid, const MultiGridNode *prev_grid, const MultiGridNode *parent_grid,
                                    const glm::uvec3 &brick_pos, uint32_t local_lod_i, const uint32_t lod_dim, uint32_t lod_width,
                                    const glm::uvec3 volume_dim, const glm::uvec3 start, const int neighbor_i, uint32_t brick_size, const bool is_finest_lod, const uint32_t delta = 1u) {
        return CSGVBrickEncoder::valueOfNeighborTemporal(grid, prev_grid, parent_grid, brick_pos,
                                                 local_lod_i, lod_dim, lod_width, volume_dim, start, neighbor_i, brick_size, is_finest_lod, delta);
    }

    static uint32_t compareWithValueOfNeighborDeltaTemporal(const MultiGridNode *grid, const MultiGridNode *prev_grid, const MultiGridNode *parent_grid,
                                                            const glm::uvec3 &brick_pos, uint32_t local_lod_i, const uint32_t lod_dim, uint32_t lod_width,
                                                            const glm::uvec3 volume_dim, const glm::uvec3 start, const int neighbor_i, uint32_t value) {
        return CSGVBrickEncoder::compareWithValueOfNeighborDeltaTemporal(grid, prev_grid, parent_grid, brick_pos, local_lod_i, lod_dim, lod_width, volume_dim, start, neighbor_i, value);
    }

    static bool isIdxTemporalValid(const glm::uvec3 pos, const uint32_t lod_width) {
        return CSGVBrickEncoder::isIdxTemporalValid(pos, lod_width);
    }
    /// Reads the next element from the brick encoding, possibly using the rANS decoder from this CompressedSegmentationVolume, and updates the state.
    uint32_t readNextLodOperationFromEncoding(const uint32_t *brick_encoding, ReadState &state, uint32_t frame) const;

    /// returns the size of the header at the beginning of each brick measured in uint32 entries.
    [[nodiscard]] uint32_t getHeaderSize() const { return getLodCountPerBrick() + (m_separate_detail ? 0 : 1); }
};

} // namespace volcanite
