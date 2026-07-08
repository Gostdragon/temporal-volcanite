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
//
// This file contains large parts of the CC0 licensed rANS implementation by Fabian Giesen, see
// https://github.com/rygorous/ryg_rans

#pragma once

#include "vvv/util/Logger.hpp"
#include "vvv/util/util.hpp"
#include "../volcanite/data/shader/cpp_glsl_include/csgv_constants.incl"
#include <cassert>

#include "ryg_rans/rans_uint32.h"

using namespace vvv;

namespace volcanite {
// ---- Stats
struct SymbolStatsByte {
    uint32_t freqs[RANS_ALPHABET_SIZE_BYTE];
    uint32_t cum_freqs[RANS_ALPHABET_SIZE_BYTE + 1];

    void count_freqs(uint8_t const *in, size_t nbytes);
    void calc_cum_freqs();
    void normalize_freqs(uint32_t target_total);
};

class RANSByte {

private:
    static const uint32_t prob_bits = 14;
    static const uint32_t prob_scale = 1 << prob_bits;

    RansEncSymbol esyms[RANS_ALPHABET_SIZE_BYTE];
    RansDecSymbol dsyms[RANS_ALPHABET_SIZE_BYTE];
    uint8_t cum2sym[prob_scale];
    SymbolStatsByte stats;
    bool has_frequency_tables = false;
    uint32_t frequency_tables_size = RANS_ALPHABET_SIZE_BYTE;

public:
    explicit RANSByte(const uint32_t *frequency_array = nullptr, const uint32_t fts = RANS_ALPHABET_SIZE_BYTE) {
        if (frequency_array)
            recomputeFrequencyTables(frequency_array);
        frequency_tables_size = fts;
    }

    void recomputeFrequencyTables(const uint32_t *frequency_array = nullptr);
    void recomputeFrequencyTables(std::vector<uint8_t> &in_bytes);

    uint32_t getFrequencyTableSize() const {
        assert(has_frequency_tables && "can't return size of frequency tables because it wasn't caluclated");
        return frequency_tables_size;
    }

    void copyCurrentFrequencyTableTo(uint32_t *frequency_array) const {
        assert(has_frequency_tables && "can't copy frequency table because it doesn't exist");
        assert(frequency_array && "invalid pointer to write buffer for frequency array");
        for (int i = 0; i < RANS_ALPHABET_SIZE_BYTE; i++)
            frequency_array[i] = stats.freqs[i];
    }

    /**
     * Replaces all 8 bit elements between start8bit (including) and end8bit (excluding)  in_packed with a rANS encoded bytestream.
     * The first 8 bit element start8bit must be the first position in a 32bit memory location.
     * @return the new end8bit endpoint measured in number of 8 bit elements
     */
    uint32_t packRANS(std::vector<uint32_t> &in_packed, uint32_t start8bit, uint32_t end8bit) const;

    uint32_t packRANS(uint32_t *in_packed, uint32_t start8bit, uint32_t end8bit) const;

    /**
     * Decodes number_of_out_elements packed half bytes to the byte array starting at out. Out will have half the size of the actual elements (since it is a vector of bytes instead of half bytes).
     */
    int unpackRANS(const uint8_t *rans_begin, uint8_t *out, size_t number_of_output_elements) const;

    /**
     * Initializes iterative decoding for reading single elements from the decoding with itr_nextSymbol(). The state is carried in both of the parameters.
     */
    void itr_initDecoding(uint32_t *rans_state, const uint8_t **rans_ptr) const;
    void itr_initDecoding(uint32_t &rans_state, uint32_t &byte_index, const uint32_t *array) const;
    /**
     * Returns the next element from the decoding given the current internal state and updates the state in the two parameters.
     */
    uint32_t itr_nextSymbol(uint32_t *rans_state, const uint8_t **rans_ptr) const;
    uint32_t itr_nextSymbol(RansState &rans_state, uint32_t &byte_index, const uint32_t *array) const;

    std::vector<uint32_t> getFrequencyArray() {
        assert(has_frequency_tables && "rANS instance has no frequency array");
        std::vector<uint32_t> out(RANS_ALPHABET_SIZE_BYTE);
        for (int i = 0; i < RANS_ALPHABET_SIZE_BYTE; i++)
            out[i] = stats.freqs[i];
        return out;
    }
    /**
     * @return an array string "uvec3[RANS_ALPHABET_SIZE_BYTE + 1 (257)](uvec3(..), ..)" with RANS_ALPHABET_SIZE_BYTE + 1 elements where each element < RANS_ALPHABET_SIZE_BYTE is (dsys.start, dsyms.freq, stats.cum_freq) and element RANS_ALPHABET_SIZE_BYTE is (0, 0, stats.cum_freq[RANS_ALPHABET_SIZE_BYTE]).
     */
    std::string getGLSLSymbolArrayString() const {
        // output our frequency tables:
        std::stringstream ss;
        // added in CompressedSegmentationVolume: ss << "uvec3[17](";
        for (int i = 0; i < RANS_ALPHABET_SIZE_BYTE; i++) {
            ss << "uvec3(" << dsyms[i].start << "," << dsyms[i].freq << "," << stats.cum_freqs[i] << "),";
        }
        ss << "uvec3(0,0," << stats.cum_freqs[RANS_ALPHABET_SIZE_BYTE] << ")";
        // added in CompressedSegmentationVolume:  )";
        return ss.str();
    }
};

} // namespace volcanite

