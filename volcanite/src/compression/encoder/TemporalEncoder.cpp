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

#include "volcanite/compression/encoder/TemporalEncoder.hpp"
#include "volcanite/compression/VolumeCompressionBase.hpp"
#include "volcanite/compression/memory_mapping.hpp"
#include "volcanite/compression/pack_byte.hpp"

#include "csgv_constants.incl"
#include "vvv/util/util.hpp"

namespace volcanite {

uint32_t TemporalEncoder::getPreviousKeyFrame(const uint32_t current_frame) const {
    for (uint32_t f = current_frame; f > 0; f--)
        if (std::find(m_keyframes.begin(), m_keyframes.end(), f) != m_keyframes.end())
            return f;

    return 0;
}

/// Cheks if the given frame is a keyframe.
/// @return if current time step is keyframe
bool TemporalEncoder::isKeyFrame(const uint32_t frame) const {
    if (std::find(m_keyframes.begin(), m_keyframes.end(), frame) != m_keyframes.end())
        return true;

    switch (m_keyframe_mode) {
    case (NO_KF):
        if (frame == 0) {
            return true;
        }
        break;
    case (EQUIDISTANT_KF):
        if (frame % EQUIDISTANT_KF_DISTANCE == 0) {
            return true;
        }
        break;
    default:
        break;
    }
    return false;
}

/// Calculates weather a time step is a keyframe and therefore does not use temporal operations for compression.
/// @return if current time step is keyframe
bool TemporalEncoder::isNewKeyFrame(const uint32_t frame, const bool is_finest_lod, const glm::uvec4 current_frequencies) {
    m_current_frequency_count = current_frequencies;

    if (std::find(m_keyframes.begin(), m_keyframes.end(), frame) != m_keyframes.end())
        return false;

    switch (m_keyframe_mode) {
    case (NO_KF):
        if (frame == 0) {
            m_keyframes.emplace_back(0);
            return true;
        }
        break;
    case (EQUIDISTANT_KF):
        if (frame % EQUIDISTANT_KF_DISTANCE == 0) {
            m_keyframes.emplace_back(frame);
            return true;
        }
        break;
    case (RATIO_KF):
        // keyframe based on the ratio of temporal operations to total operations
        if (frame - getPreviousKeyFrame(frame) >= 5) {
            m_keyframes.emplace_back(frame);
            return true;
        }

        if (is_finest_lod) {
            if (static_cast<float>(m_current_frequency_count[3]) / (m_current_frequency_count[2] + m_current_frequency_count[3]) <= (1.f - TOTAL_OP_COUNT_MAX_DIFFERENCE) * m_frequency_ratios[3]) {
                m_keyframes.emplace_back(frame);
                return true;
            }
        } else {
            if (static_cast<float>(m_current_frequency_count[1]) / (m_current_frequency_count[0] + m_current_frequency_count[1]) <= (1.f - TOTAL_OP_COUNT_MAX_DIFFERENCE) * m_frequency_ratios[2]) {
                m_keyframes.emplace_back(frame);
                return true;
            }
        }
        break;
    default:
        throw std::runtime_error("Unknown keyframe mode.");
    }
    return false;
}

void TemporalEncoder::copyBrickTemporal(uint32_t *output_brick, std::vector<uint32_t> *prev_brick, uint32_t curr_brick_start, uint32_t curr_lod, uint32_t target_lod, uint32_t curr_lod_width, uint32_t curr_index_step, uint32_t i, uint32_t frame, bool is_temporal_stop_bit, uint32_t non_temporal_stop_value) const {
    assert(is_temporal_stop_bit || non_temporal_stop_value != INVALID && "Copy brick temporal for the non temporal stop bit is only allowed with a valid label != INVALID");
    uint32_t index_step = curr_index_step;
    uint32_t lod_dim = (m_brick_size / curr_lod_width);
    // fill the whole subtree with the prev values
    for (int lod = curr_lod; lod <= target_lod; lod++) {
        for (uint32_t n = i; n < i + curr_index_step; n += index_step) {
            auto curr_idx = curr_brick_start + indexOfBrickPos(enumBrickPos(n) / curr_lod_width);
            if (is_temporal_stop_bit) {
                auto label_wo_tmp_bit = prev_brick->at(curr_idx) & ~(1u << 31);
                prev_brick->at(curr_idx) = glm::bitfieldInsert(label_wo_tmp_bit, (frame & 1u), 31, 1);
                output_brick[curr_idx] = label_wo_tmp_bit;
            } else {
                prev_brick->at(curr_idx) = glm::bitfieldInsert(non_temporal_stop_value, (frame & 1u), 31, 1);
                output_brick[curr_idx] = non_temporal_stop_value;
            }
        }
        index_step /= 8;
        curr_lod_width /= 2;
        lod_dim = m_brick_size / glm::max(1u, curr_lod_width);
        curr_brick_start -= lod_dim * lod_dim * lod_dim;
    }
}

uint32_t TemporalEncoder::valueOfNeighbor(const std::vector<unsigned>::pointer brick, const std::vector<unsigned>::pointer parent_brick, const glm::uvec3 &brick_pos,
                                          const uint32_t child_index, const uint32_t lod_width,
                                          const uint32_t brick_size, const int neighbor_i) {
    assert(lod_width > 0);
    assert(child_index < 8);
    // find the position of the neighbor
    glm::ivec3 neighbor_pos = glm::ivec3(brick_pos) + neighbor[child_index][neighbor_i] * static_cast<int>(lod_width);
    if (glm::any(glm::lessThan(neighbor_pos, glm::ivec3(0))) || glm::any(glm::greaterThanEqual(neighbor_pos, glm::ivec3(static_cast<int>(brick_size))))) {
        // this is only called during decompression in which case nothing outside the volume should be referenced
        assert(false && "Invalid neighbor reference!");
        return INVALID;
    }
    // find the index of the neighbor within the brick array
    uint32_t neighbor_index = indexOfBrickPos(glm::uvec3(neighbor_pos));

    // in case we want to access a neighbor that is not already existing on this level
    // (neighbor_i > our_i or any element of neighbor[child_index][neighbor_i] is positive), we have to
    // round down to the parent element of this element (lod_width*8)
    if (glm::any(glm::greaterThan(neighbor[child_index][neighbor_i], glm::ivec3(0)))) {
        neighbor_index -= neighbor_index % (lod_width * lod_width * lod_width * 8);
        // shift the index to the index of the desired lod
        neighbor_index = indexOfBrickPos(enumBrickPos(neighbor_index) / (lod_width * 2u));
        return parent_brick[neighbor_index];
    }

    // shift the index to the index of the desired lod
    neighbor_index = indexOfBrickPos(enumBrickPos(neighbor_index) / lod_width);

    // since we don't check here if we're out of bounds of the volume, it CAN happen that a value is INVALID in the encoding
    // in the decoding, such a neighbor should never be accessed
    assert(brick[neighbor_index] != INVALID && "Trying to access a neighbor that was not yet set!");

    // return value of neighbor or parent neighbor in brick
    return brick[neighbor_index];
}

uint32_t TemporalEncoder::valueOfNeighborTemporal(const std::vector<unsigned>::pointer prev_brick, const glm::uvec3 &brick_pos,
                                                  const uint32_t child_index, const uint32_t lod_width,
                                                  const glm::uvec3 valid_brick_size, const int neighbor_i, const uint32_t frame, const uint32_t delta) {
    assert(lod_width > 0);
    assert(child_index < 8);
    // find the position of the neighbor
    glm::ivec3 neighbor_pos = glm::ivec3(brick_pos) + neighbor[child_index][neighbor_i] * static_cast<int>(delta) * static_cast<int>(lod_width);
    if (glm::any(glm::lessThan(neighbor_pos, glm::ivec3(0))) || glm::any(glm::greaterThanEqual(neighbor_pos, glm::ivec3(valid_brick_size)))) {
        // this is only called during decompression in which case nothing outside the volume should be referenced
        assert(false && "Invalid neighbor reference!");
        return INVALID;
    }
    // find the index of the neighbor within the brick array
    uint32_t neighbor_index = indexOfBrickPos(glm::uvec3(neighbor_pos));

    // in case we want to access a neighbor that already overwritten during encoding
    // (neighbor_i < our_i or any element of neighbor[child_index][neighbor_i] is negative), we have to
    // round down to the parent element of this element (lod_width*8)
    if (glm::any(glm::lessThan(neighbor[child_index][neighbor_i], glm::ivec3(0))))
        return INVALID;

    // shift the index to the index of the desired lod
    neighbor_index = indexOfBrickPos(glm::uvec3(neighbor_pos) / lod_width);

    // since we don't check here if we're out of bounds of the volume, it CAN happen that a value is INVALID in the encoding
    // in the decoding, such a neighbor should never be accessed
    if ((prev_brick[neighbor_index] & ~(1u << 31)) == INVALID)
        int a = 0;
    assert((prev_brick[neighbor_index] & ~(1u << 31)) != INVALID && "Trying to access a neighbor that was not yet set!");

    // return value of neighbor or parent neighbor in brick
    if (glm::bitfieldExtract(prev_brick[neighbor_index], 31, 1) == (1u & frame)) {
        int a = 0;
    }
    return prev_brick[neighbor_index] & ~(1u << 31);
}


void TemporalEncoder::verifyBrickCompression(const uint32_t *brick_encoding, uint32_t brick_encoding_length,
                                             const uint32_t *detail_encoding, uint32_t detail_encoding_length,
                                             std::ostream &error) const {

    uint32_t header_size = getHeaderSize();
    uint32_t lod_count = getLodCountPerBrick();
    uint32_t header_start_lods = lod_count - (detail_encoding ? 1 : 0);

    // check brick having an encoding length greater than header size + 1 operation + 1 palette entry
    if (brick_encoding_length < header_size + 1u + 1u)
        error << " brick encoding is shorter than minimum. (header size + 1 encoding + 1 palette)=" << (header_size + 2) << " but is " << brick_encoding_length << "\n";

    // check first header entry being header_size * 4
    if (brick_encoding[0] != header_size * 4u)
        error << "  first encoding starts 8bit must be header*4=" << (header_size * 4u) << " but is " << brick_encoding[0] << "\n";

    // check encoding starts being in ascending order
    // note: the header count the number of entries, except the last entry when using double table rANS
    // for which this entry refers to the raw 8 bit index at which the detail encoding starts AFTER packing the earlier LoDs
    // for (int l = 1; l < header_start_lods - (m_encoding_mode == DOUBLE_TABLE_RANS_ENC ? 1 : 0); l++) {
    for (int l = 1; l < header_start_lods - 1; l++) {
        long distance = static_cast<long>(brick_encoding[l]) - static_cast<long>(brick_encoding[l - 1]);
        if (distance < 0l) {
            error << "  encoding starts are not in ascending order (distance " << distance << " for LoD " << l << ")\n";
            break;
        } else if (distance > m_brick_size * m_brick_size * m_brick_size) {
            error << "  encoding starts between LoDs are too far away\n";
            break;
        }
    }

    // Brick headers do no longer store LOD palette starts
    //    // check palette start of first LoD being 0 and second LoD being 1
    //    if(brick_encoding[header_start_lods] != 0u)
    //        error << "  first palette start must be 0 but is " << brick_encoding[header_start_lods] << "\n";
    //    if(brick_encoding[header_start_lods + 1u] != 1u)
    //        error << "  second palette start must be 1 but is " << brick_encoding[header_start_lods + 1u] << "\n";
    //    // check palette starts being in ascending order
    //    for(int l = 2u; l <= lod_count + 1; l++) {
    //        if(brick_encoding[header_start_lods + l] < brick_encoding[header_start_lods + l - 1]) {
    //            error << "  palette starts are not in ascending order\n";
    //            break;
    //        }
    //    }

    uint32_t palette_size = brick_encoding[getPaletteSizeHeaderIndex()];
    // check palette size not being zero
    if (palette_size == 0u) {
        error << "  palette size is zero\n";
    }

    // if rANS encoding is used, the operation count does not count 4 bit elements (variable bit-length).
    // only check the palette size.
    else if (m_encoding_mode != NIBBLE_ENC && palette_size > brick_encoding_length) {
        error << "  palette size (" << palette_size << ") is longer than the total brick encoding\n";
    }

    // check detail encoding having at least 1 entry
    if (m_separate_detail) {
        if (detail_encoding_length < 1l) {
            error << "  brick detail encoding is missing with length " << detail_encoding_length << "\n";
        }
    }
}

// BRICK MEMORY LAYOUT for L = log2(brick_size) LODs
// HEADER                 ENCODING:
// 8bit_encoding_start[0, 1, .. L-1], palette_start[0, 1 .. L], 8bit_encoding_padded_to32bit[0, 1, .. L], 32bit_palette[L, .., 1, 0]
//       header_size*4 ᒧ                always zero ᒧ  ∟ .. one  ∟ palette size
uint32_t TemporalEncoder::encodeBrick(const std::vector<uint32_t> &volume, std::vector<uint32_t> &out, const glm::uvec3 start, const glm::uvec3 volume_dim, const bool temporal_compression) const {
    assert(m_rans_initialized);

    std::vector<uint32_t> palette;
    glm::uvec3 volume_pos, brick_pos;

    const uint32_t lod_count = getLodCountPerBrick();
    const uint32_t header_size = getHeaderSize();
    uint32_t out_i = header_size * 4u; // write head position in out, counted as number of encoded 8 bit elements

    // we need to keep track of the current brick status from coarsest to finest level to determine the right operations
    // basically do an implicit decoding while we're encoding
    uint32_t parent_value;
    uint32_t value;
    uint32_t child_index; // index of all children with the same coarser parent element, in 0 - 7, used for parent_value and neighbor-lookup index

    // construct the multigrid on this brick that we want to represent in this encoding
    std::vector<MultiGridNode> multigrid;
    VolumeCompressionBase::constructMultiGrid(multigrid, volume, volume_dim, start, m_brick_size,
                                              m_op_mask & OP_STOP_BIT, true); // for the first frame mark_constant_regions can be set to true (in case of STOP_BIT_BYTE usage)

    // we start with the coarsest LOD, which is always a PALETTE_ADV of the max occuring value in the whole brick
    // we handle this here because it allows us to skip some special handling (for example checking if the palette is empty) in the following loop
    // in theory, we could start with a finer level here too and skip the first levels (= Carsten's original idea)
    out[0] = out_i;      // LoD start position
    out[lod_count] = 0u; // palette start position (from back)
    uint32_t muligrid_lod_start = multigrid.size() - 1;
    if (multigrid[muligrid_lod_start].constant_subregion) {
        write8Bit(out, 0u, out_i++, PALETTE_ADV | STOP_BIT_BYTE);
    } else {
        write8Bit(out, 0u, out_i++, PALETTE_ADV);
    }
    palette.push_back(multigrid[muligrid_lod_start].label);

    // DEBUG
    uint32_t parent_counter = 0;

    // now we iteratively refine from coarse (8 elements in the brick) to finest (brick_size^3 elements in the brick) levels
    uint32_t current_inv_lod = 1u;
    for (uint32_t lod_width = m_brick_size / 2u; lod_width > 0u; lod_width /= 2u) {
        // write to header: keep track of where the new LODs start as number of 8bit
        out[current_inv_lod] = out_i;
        // out[lod_count + current_inv_lod] = static_cast<uint32_t>(palette.size()); (not writing LOD palette sizes anymore)

        // in the multigrid, LODs are ordered from finest to coarsest, so we have to go through them in reverse.
        uint32_t lod_dim = (m_brick_size / lod_width);
        uint32_t parent_multigrid_lod_start = muligrid_lod_start;
        muligrid_lod_start -= lod_dim * lod_dim * lod_dim;

        bool in_detail_lod = current_inv_lod == lod_count - 1u;

        for (uint32_t i = 0; i < m_brick_size * m_brick_size * m_brick_size; i += lod_width * lod_width * lod_width) {
            // we don't store any operations for a grid node that would lie completely outside the volume
            // if this is problematic, and we would like to always handle a full brick, we could output anything here and thus just write STOP_BIT_BYTE.
            brick_pos = enumBrickPos(i);
            volume_pos = start + brick_pos;
            // every 8th element (we span 2*2*2=8 elements of the coarse LOD above), we fetch the new parent
            child_index = (i % (lod_width * lod_width * lod_width * 8)) / (lod_width * lod_width * lod_width);
            if (child_index == 0) {
                assert(parent_counter <= 8 && "parent element would be used for more than 8 elements!");

                // if this subtree is already filled (because in a previous LOD we set a STOP_BIT_BYTE for this area), the last element of this block is set, and we can skip it
                // note that this will also happen if this grid node lies completely outside the volume because some parent would've been set to STOP_BIT_BYTE earlier
                // our parent spanned 8 elements of this finer current level, so we need to look at the element 7 indices further
                if (multigrid[parent_multigrid_lod_start +
                              voxel_pos2idx(brick_pos / lod_width / 2u, glm::uvec3(lod_dim / 2u))]
                        .constant_subregion) {
                    parent_counter = 0;
                    i += (lod_width * lod_width * lod_width * 7);
                    continue;
                }

                parent_counter = 0;
                parent_value = multigrid[parent_multigrid_lod_start +
                                         voxel_pos2idx(brick_pos / lod_width / 2u, glm::uvec3(lod_dim / 2u))]
                                   .label;
                assert(parent_value != INVALID && "parent element in brick was not set in previous LOD!");
            }
            parent_counter++;

            value = multigrid[muligrid_lod_start + voxel_pos2idx(brick_pos / lod_width, glm::uvec3(lod_dim))].label;
            assert(value != INVALID && "Original volume mustn't contain the INVALID magic value!");

            uint32_t operation = 0u;
            // if the whole subtree from here has this parent_value, we can set a stop sign and fill the whole brick area of the subtree
            // note that grid nodes outside the volume are by definition also homogeneous
            if (lod_width > 1 && multigrid[muligrid_lod_start + voxel_pos2idx(brick_pos / lod_width, glm::uvec3(lod_dim))].constant_subregion) {
                operation = STOP_BIT_BYTE;
            }
            // determine operation for the next entry
            [[likely]]
            if ((m_op_mask & OP_PARENT_BIT) && value == parent_value)
                operation |= PARENT;
            else if ((m_op_mask & OP_NEIGHBORX_BIT) && valueOfNeighbor(multigrid.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, m_brick_size, 0) == value)
                operation |= NEIGHBOR_X;
            else if ((m_op_mask & OP_NEIGHBORY_BIT) && valueOfNeighbor(multigrid.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, m_brick_size, 1) == value)
                operation |= NEIGHBOR_Y;
            else if ((m_op_mask & OP_NEIGHBORZ_BIT) && valueOfNeighbor(multigrid.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, m_brick_size, 2) == value)
                operation |= NEIGHBOR_Z;
            else if ((m_op_mask & OP_PALETTE_LAST_BIT) && palette.back() == value)
                operation |= PALETTE_LAST;
            else {
                // reuse the n-DELTA palette value where 0 < DELTA
                uint32_t palette_delta = static_cast<uint32_t>(std::find(palette.rbegin(), palette.rend(), value) - palette.rbegin());
                if ((m_op_mask & OP_PALETTE_D_BIT) && palette_delta < palette.size() && palette_delta <= MAX_PALETTE_DELTA_DISTANCE) {
                    assert(palette.at(palette.size() - palette_delta - 1u) == value && "palette label does not fit for delta");
                    assert(palette_delta > 0u && "palette delta 0 should've been caught by the palette_last value!");

                    if (m_op_mask & OP_USE_OLD_PAL_D_BIT) {
                        // the old mode stores only one single 4 bit element for the delta: 0 < palette_delta < 17u
                        if (palette_delta < 17u) {
                            write8Bit(out, 0u, out_i++, operation | PALETTE_D);
                            // "0" case is already handled by PALETTE_LAST, so we only consider case 1 to 16 in 4 bits
                            operation = palette_delta - 1u;
                        } else {
                            // otherwise, add a new palette entry
                            palette.push_back(value);
                            operation |= PALETTE_ADV;
                        }
                    } else {
                        palette_delta--;                                                     // the "0" case is already handled by PALETTE_LAST. Only consider cases 1 ... MAX_PALETTE_DELTA_DISTANCE
                        int palette_delta_shift = (glm::findMSB(palette_delta) / 3 + 1) * 3; // start one after the MSB 3 bit package
                        // the operation stream will consist of
                        // [PALETTE_D | STOP_BIT_BYTE] [CONTINUE_DELTA_BIT][DELTA 1st 3 MSB] [CONTINUE_DELTA_BIT][DELTA 2nd 3 MSB] ...
                        // Jeder Eintrag [ continuation ][ bit2 ][ bit1 ][ bit0 ], |= 8u setzt das continuation bit
                        operation |= PALETTE_D;
                        do {
                            write8Bit(out, 0u, out_i++, operation);
                            palette_delta_shift -= 3;                                // move over to next three bits
                            operation = (palette_delta >> palette_delta_shift) & 7u; // write the next 3 most-significant bits of delta
                            operation |= (palette_delta_shift > 0u ? 8u : 0u);       // set the 4th MSB of this entry if delta has bits remaining
                        } while (palette_delta_shift > 0u);
                    }
                } else { // if nothing helps, add a completely new palette entry
                    palette.push_back(value);
                    operation |= PALETTE_ADV;
                }
            }

            assert(operation < RANS_ALPHABET_SIZE_BYTE && "only 8 bit operations are allowed");
            write8Bit(out, 0u, out_i++, operation);

            assert(value != INVALID);
        }

        // pack all previous levels via rANS encoding if we're at the second last LoD (last LoD of non-detail encoding)
        // NOTE: the old out_i and header starts count in number of elements. the following out_i counts in 8bit
        if (current_inv_lod == lod_count - 2u) {
            out_i = m_rans.packRANS(out, out[0], out_i);
            // the detail encoding has to start at a new 32bit element (which is guaranteed by our rANS output)
            assert(out_i % 4u == 0u && "next element after rANS output should start at a new uint32_t element");
        }
        // pack the detail (=finest LOD) via rANS encoding.
        // We have a separate rANS encoder here because the detail level does not use stop bits => different operation frequencies
        else if (in_detail_lod) {
            out_i = m_detail_rans.packRANS(out, out[current_inv_lod], out_i);
        }

        current_inv_lod++;
    }

    // last entry of our header stores the palette size
    out[getPaletteSizeHeaderIndex()] = palette.size();
    // now we calculate everything in 32 bit elements. round up to start the palette at an uint32_t index but AFTER the last encoding element
    while (out_i % 4u != 0u)
        write8Bit(out, 0u, out_i++, 0u); // -> Padding und durch reverse später so insgesamt Vielfache von 32bit
    out_i /= 4u;
    // palette is added in reverse order at the end to be read from encoding back to front
    for (int i = static_cast<int>(palette.size()) - 1; i >= 0; i--) {
        out.at(out_i++) = palette.at(i);
    }

    if (out_i >= out.size())
        throw std::runtime_error("out doesn't provide enough memory for encoded brick, writing outside of allocated region");
    return out_i; // we return the number of uint32_t elements that we used
}

uint32_t TemporalEncoder::temporalEncodeBrick(const std::vector<uint32_t> &volume, const std::vector<uint32_t> &prev_volume, std::vector<uint32_t> &out, glm::uvec3 start, glm::uvec3 volume_dim, glm::uvec4 &current_frequency_count, const uint32_t frame) const {
    assert(m_rans_initialized);

    std::vector<uint32_t> palette;
    glm::uvec3 volume_pos, brick_pos;

    const uint32_t lod_count = getLodCountPerBrick();
    const uint32_t header_size = getHeaderSize();
    uint32_t out_i = header_size * 4u; // write head position in out, counted as number of encoded 8 bit elements

    // we need to keep track of the current brick status from coarsest to finest level to determine the right operations
    // basically do an implicit decoding while we're encoding
    uint32_t parent_value;
    uint32_t value;
    uint32_t child_index; // index of all children with the same coarser parent element, in 0 - 7, used for parent_value and neighbor-lookup index
    uint32_t d = 0;

    // construct the multigrid on this brick that we want to represent in this encoding
    std::vector<MultiGridNode> multigrid, multigrid_prev;
    if (m_op_mask & OP_TEMPORAL_BITS)
        VolumeCompressionBase::constructMultiGrid(multigrid_prev, prev_volume, volume_dim, start, m_brick_size,
                                                   m_op_mask & OP_STOP_BIT, true);

    VolumeCompressionBase::constructMultiGrid(multigrid, volume, volume_dim, start, m_brick_size,
                                              m_op_mask & OP_STOP_BIT, true, multigrid_prev, (m_op_mask & OP_TEMPORAL_STOP_BIT) && !isKeyFrame(frame));

    // we start with the coarsest LOD, which is always a PALETTE_ADV of the max occuring value in the whole brick
    // we handle this here because it allows us to skip some special handling (for example checking if the palette is empty) in the following loop
    // in theory, we could start with a finer level here too and skip the first levels (= Carsten's original idea)
    out[0] = out_i;      // LoD start position
    out[lod_count] = 0u; // palette start position (from back)
    uint32_t muligrid_lod_start = multigrid.size() - 1;
    if (multigrid[muligrid_lod_start].constant_subregion) {
        current_frequency_count[KEYFRAME_COARSE] += (std::pow(8, lod_count - 1) - 1) / 7.f;
        current_frequency_count[KEYFRAME_FINEST] += std::pow(8, lod_count - 1);
        write8Bit(out, 0u, out_i++, PALETTE_ADV | STOP_BIT_BYTE);
    } else if (multigrid[muligrid_lod_start].temporal_equal_subregions) {
        write8Bit(out, 0u, out_i++, PALETTE_ADV | TEMPORAL_STOP_BIT_BYTE);
        current_frequency_count[NON_KEYFRAME_COARSE] += (std::pow(8, lod_count - 1) - 1) / 7.f;
        current_frequency_count[NON_KEYFRAME_FINEST] += std::pow(8, lod_count - 1);
    } else {
        write8Bit(out, 0u, out_i++, PALETTE_ADV);
        current_frequency_count[KEYFRAME_COARSE]++;
    }
    palette.push_back(multigrid[muligrid_lod_start].label);

    // DEBUG
    uint32_t parent_counter = 0;

    // now we iteratively refine from coarse (8 elements in the brick) to finest (brick_size^3 elements in the brick) levels
    uint32_t current_inv_lod = 1u;
    for (uint32_t lod_width = m_brick_size / 2u; lod_width > 0u; lod_width /= 2u) {
        // write to header: keep track of where the new LODs start as number of 8bit
        out[current_inv_lod] = out_i;
        // out[lod_count + current_inv_lod] = static_cast<uint32_t>(palette.size()); (not writing LOD palette sizes anymore)

        // in the multigrid, LODs are ordered from finest to coarsest, so we have to go through them in reverse.
        uint32_t lod_dim = (m_brick_size / lod_width);
        uint32_t parent_multigrid_lod_start = muligrid_lod_start;
        muligrid_lod_start -= lod_dim * lod_dim * lod_dim;

        bool in_detail_lod = current_inv_lod == lod_count - 1u;

        for (uint32_t i = 0; i < m_brick_size * m_brick_size * m_brick_size; i += lod_width * lod_width * lod_width) {
            // we don't store any operations for a grid node that would lie completely outside the volume
            // if this is problematic, and we would like to always handle a full brick, we could output anything here and thus just write STOP_BIT_BYTE.
            brick_pos = enumBrickPos(i);
            volume_pos = start + brick_pos;
            // This test is obsolete: stop bits are set for all voxels on borders of the volume (where the brick would extend outside the volume dimension)
            // if (glm::any(glm::greaterThanEqual(volume_pos, volume_dim)))
            // continue;

            // every 8th element (we span 2*2*2=8 elements of the coarse LOD above), we fetch the new parent
            child_index = (i % (lod_width * lod_width * lod_width * 8)) / (lod_width * lod_width * lod_width);
            if (child_index == 0) {
                assert(parent_counter <= 8 && "parent element would be used for more than 8 elements!");

                // if this subtree is already filled (because in a previous LOD we set a STOP_BIT_BYTE for this area), the last element of this block is set, and we can skip it
                // note that this will also happen if this grid node lies completely outside the volume because some parent would've been set to STOP_BIT_BYTE earlier
                // our parent spanned 8 elements of this finer current level, so we need to look at the element 7 indices further
                if (multigrid[parent_multigrid_lod_start + voxel_pos2idx(brick_pos / lod_width / 2u, glm::uvec3(lod_dim / 2u))]
                              .constant_subregion ||
                    multigrid[parent_multigrid_lod_start + voxel_pos2idx(brick_pos / lod_width / 2u, glm::uvec3(lod_dim / 2u))]
                              .temporal_equal_subregions) {
                    parent_counter = 0;
                    i += (lod_width * lod_width * lod_width * 7);
                    continue;
                }

                parent_counter = 0;
                parent_value = multigrid[parent_multigrid_lod_start +
                                         voxel_pos2idx(brick_pos / lod_width / 2u, glm::uvec3(lod_dim / 2u))]
                                   .label;
                assert(parent_value != INVALID && "parent element in brick was not set in previous LOD!");
            }
            parent_counter++;

            value = multigrid[muligrid_lod_start + voxel_pos2idx(brick_pos / lod_width, glm::uvec3(lod_dim))].label;
            assert(value != INVALID && "Original volume mustn't contain the INVALID magic value!");

            uint32_t operation = 0u;
            // if the whole subtree from here has this parent_value, we can set a stop sign and fill the whole brick area of the subtree
            // note that grid nodes outside the volume are by definition also homogeneous
            if (lod_width > 1 && multigrid[muligrid_lod_start + voxel_pos2idx(brick_pos / lod_width, glm::uvec3(lod_dim))].constant_subregion) {
                operation = STOP_BIT_BYTE;
                if (glm::all(glm::lessThan(volume_pos, volume_dim))) {
                    // (8^(h-1) - 8^(d+1)) / (7 * 8^d), where h is the height of the tree and d is the level of the root of the subtree
                    current_frequency_count[KEYFRAME_COARSE] += ((1u << 3 * (lod_count - 1)) - (1u << 3 * (current_inv_lod + 1))) / (7.f * (1u << 3 * (current_inv_lod)));
                    current_frequency_count[KEYFRAME_FINEST] += 1u << 3 * (lod_count - 1 - current_inv_lod);
                }
            } else if (lod_width > 1 && multigrid[muligrid_lod_start + voxel_pos2idx(brick_pos / lod_width, glm::uvec3(lod_dim))].temporal_equal_subregions) {
                operation = TEMPORAL_STOP_BIT_BYTE;
                if (glm::all(glm::lessThan(volume_pos, volume_dim))) {
                    current_frequency_count[NON_KEYFRAME_COARSE] += ((1u << 3 * (lod_count - 1)) - (1u << 3 * (current_inv_lod + 1))) / (7.f * (1u << 3 * (current_inv_lod)));
                    current_frequency_count[NON_KEYFRAME_FINEST] += 1u << 3 * (lod_count - 1 - current_inv_lod);
                }
            }

            bool is_temp_op = false;
            // determine operation for the next entry
            [[likely]]
            if ((m_op_mask & OP_PARENT_BIT) && value == parent_value)
                operation |= PARENT;
            else if ((m_op_mask & OP_NEIGHBORX_BIT) && valueOfNeighbor(multigrid.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, m_brick_size, 0) == value)
                operation |= NEIGHBOR_X;
            else if ((m_op_mask & OP_NEIGHBORY_BIT) && valueOfNeighbor(multigrid.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, m_brick_size, 1) == value)
                operation |= NEIGHBOR_Y;
            else if ((m_op_mask & OP_NEIGHBORZ_BIT) && valueOfNeighbor(multigrid.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, m_brick_size, 2) == value)
                operation |= NEIGHBOR_Z;
            else if ((m_op_mask & OP_PALETTE_LAST_BIT) && palette.back() == value)
                operation |= PALETTE_LAST;
            else if ((m_op_mask & OP_TEMPORAL_LAST_BIT) && !isKeyFrame(frame) && isIdxTemporalValid(brick_pos, 1u) && value == multigrid_prev[muligrid_lod_start + voxel_pos2idx(brick_pos / lod_width, glm::uvec3(lod_dim))].label) {
                operation |= TEMPORAL_LAST;
                is_temp_op = true;
            } else if ((m_op_mask & OP_TEMPORAL_NEIGHBORX_BIT) && !isKeyFrame(frame) && valueOfNeighborTemporal(multigrid.data() + muligrid_lod_start, multigrid_prev.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, lod_width, volume_dim, start, 0, m_brick_size, current_inv_lod == lod_count - 1u) == value) {
                operation |= TEMPORAL_NEIGHBOR_X;
                is_temp_op = true;
            } else if ((m_op_mask & OP_TEMPORAL_NEIGHBORY_BIT) && !isKeyFrame(frame) && valueOfNeighborTemporal(multigrid.data() + muligrid_lod_start, multigrid_prev.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, lod_width, volume_dim, start, 1, m_brick_size, current_inv_lod == lod_count - 1u) == value) {
                operation |= TEMPORAL_NEIGHBOR_Y;
                is_temp_op = true;
            } else if ((m_op_mask & OP_TEMPORAL_NEIGHBORZ_BIT) && !isKeyFrame(frame) && valueOfNeighborTemporal(multigrid.data() + muligrid_lod_start, multigrid_prev.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, lod_width, volume_dim, start, 2, m_brick_size, current_inv_lod == lod_count - 1u) == value) {
                operation |= TEMPORAL_NEIGHBOR_Z;
                is_temp_op = true;
            } else if ((m_op_mask & OP_TEMPORAL_DELTA_X_BIT) && !isKeyFrame(frame) && (d = compareWithValueOfNeighborDeltaTemporal(multigrid.data() + muligrid_lod_start, multigrid_prev.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, lod_width, volume_dim, start, 0, value), d > 0)) {
                operation |= TEMPORAL_DELTA_X;
                operation |= (d - 2u) << 4;
                is_temp_op = true;
            } else if ((m_op_mask & OP_TEMPORAL_DELTA_Y_BIT) && !isKeyFrame(frame) && (d = compareWithValueOfNeighborDeltaTemporal(multigrid.data() + muligrid_lod_start, multigrid_prev.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, lod_width, volume_dim, start, 1, value), d > 0)) {
                operation |= TEMPORAL_DELTA_Y;
                operation |= (d - 2u) << 4;
                is_temp_op = true;
            } else if ((m_op_mask & OP_TEMPORAL_DELTA_Z_BIT) && !isKeyFrame(frame) && (d = compareWithValueOfNeighborDeltaTemporal(multigrid.data() + muligrid_lod_start, multigrid_prev.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, lod_width, volume_dim, start, 2, value), d > 0)) {
                operation |= TEMPORAL_DELTA_Z;
                operation |= (d - 2u) << 4;
                is_temp_op = true;
            }
            else {
                // reuse the n-DELTA palette value where 0 < DELTA
                uint32_t palette_delta = static_cast<uint32_t>(std::find(palette.rbegin(), palette.rend(), value) - palette.rbegin());
                if ((m_op_mask & OP_PALETTE_D_BIT) && palette_delta < palette.size() && palette_delta <= MAX_PALETTE_DELTA_DISTANCE) {
                    assert(palette.at(palette.size() - palette_delta - 1u) == value && "palette label does not fit for delta");
                    assert(palette_delta > 0u && "palette delta 0 should've been caught by the palette_last value!");

                    if (m_op_mask & OP_USE_OLD_PAL_D_BIT) {
                        // the old mode stores only one single 4 bit element for the delta: 0 < palette_delta < 17u
                        if (palette_delta < 17u) {
                            write8Bit(out, 0u, out_i++, operation | PALETTE_D);
                            // "0" case is already handled by PALETTE_LAST, so we only consider case 1 to 16 in 4 bits
                            operation = palette_delta - 1u;
                        } else {
                            // otherwise, add a new palette entry
                            palette.push_back(value);
                            operation |= PALETTE_ADV;
                        }
                    } else {
                        palette_delta--;                                                     // the "0" case is already handled by PALETTE_LAST. Only consider cases 1 ... MAX_PALETTE_DELTA_DISTANCE
                        int palette_delta_shift = (glm::findMSB(palette_delta) / 3 + 1) * 3; // start one after the MSB 3 bit package
                        // the operation stream will consist of
                        // [PALETTE_D | STOP_BIT_BYTE] [CONTINUE_DELTA_BIT][DELTA 1st 3 MSB] [CONTINUE_DELTA_BIT][DELTA 2nd 3 MSB] ...
                        // Jeder Eintrag [ continuation ][ bit2 ][ bit1 ][ bit0 ], |= 8u setzt das continuation bit
                        operation |= PALETTE_D;
                        do {
                            write8Bit(out, 0u, out_i++, operation);
                            palette_delta_shift -= 3;                                // move over to next three bits
                            operation = (palette_delta >> palette_delta_shift) & 7u; // write the next 3 most-significant bits of delta
                            operation |= (palette_delta_shift > 0u ? 8u : 0u);       // set the 4th MSB of this entry if delta has bits remaining
                        } while (palette_delta_shift > 0u);
                    }
                } else { // if nothing helps, add a completely new palette entry
                    palette.push_back(value);
                    operation |= PALETTE_ADV;
                }
            }

            assert(operation < RANS_ALPHABET_SIZE_BYTE && "only 8 bit operations are allowed");

            if (glm::all(glm::lessThan(volume_pos, volume_dim))) {
                if (in_detail_lod) {
                    if (is_temp_op)
                        current_frequency_count[NON_KEYFRAME_FINEST]++;
                    else
                        current_frequency_count[KEYFRAME_FINEST]++;
                } else {
                    if (is_temp_op)
                        current_frequency_count[NON_KEYFRAME_COARSE]++;
                    else
                        current_frequency_count[KEYFRAME_COARSE]++;
                }
            }

            write8Bit(out, 0u, out_i++, operation);

            assert(value != INVALID);
        }

        // pack keyframe and non keyframes wih different rANS encoding if temporal rANS are used
        if (!m_use_temporal_rans || isKeyFrame(frame)) {
            // pack all previous levels via rANS encoding if we're at the second last LoD (last LoD of non-detail encoding)
            // NOTE: the old out_i and header starts count in number of elements. the following out_i counts in 8bit
            if (current_inv_lod == lod_count - 2u) {
                out_i = m_rans.packRANS(out, out[0], out_i);
                // the detail encoding has to start at a new 32bit element (which is guaranteed by our rANS output)
                assert(out_i % 4u == 0u && "next element after rANS output should start at a new uint32_t element");
            }
            // pack the detail (=finest LOD) via rANS encoding.
            // We have a separate rANS encoder here because the detail level does not use stop bits => different operation frequencies
            else if (in_detail_lod) {
                out_i = m_detail_rans.packRANS(out, out[current_inv_lod], out_i);
            }
        } else {
            // pack all previous levels via rANS encoding if we're at the second last LoD (last LoD of non-detail encoding)
            // NOTE: the old out_i and header starts count in number of elements. the following out_i counts in 8bit
            if (current_inv_lod == lod_count - 2u) {
                out_i = m_temporal_rans.packRANS(out, out[0], out_i);
                // the detail encoding has to start at a new 32bit element (which is guaranteed by our rANS output)
                assert(out_i % 4u == 0u && "next element after rANS output should start at a new uint32_t element");
            }
            // pack the detail (=finest LOD) via rANS encoding.
            // We have a separate rANS encoder here because the detail level does not use stop bits => different operation frequencies
            else if (in_detail_lod) {
                out_i = m_temporal_detail_rans.packRANS(out, out[current_inv_lod], out_i);
            }
        }
        current_inv_lod++;
    }

    // last entry of our header stores the palette size
    out[getPaletteSizeHeaderIndex()] = palette.size();
    // now we calculate everything in 32 bit elements. round up to start the palette at an uint32_t index but AFTER the last encoding element
    while (out_i % 4u != 0u)
        write8Bit(out, 0u, out_i++, 0u); // -> Padding und durch reverse später so insgesamt Vielfache von 32bit
    out_i /= 4u;
    // palette is added in reverse order at the end to be read from encoding back to front
    for (int i = static_cast<int>(palette.size()) - 1; i >= 0; i--) {
        out.at(out_i++) = palette.at(i);
    }

    if (out_i >= out.size())
        throw std::runtime_error("out doesn't provide enough memory for encoded brick, writing outside of allocated region");
    return out_i; // we return the number of uint32_t elements that we used
}


// output_brick and prev_brick store all lods now
// access finer lod (current_lod > 0) through  auto idx_finer_lod = brick_start - (lod_dim * 2u * lod_dim * 2u * lod_dim * 2u) + indexOfBrickPos(enumBrickPos(i) / (lod_width / 2));
//                                                                 |-------------------child_brick_start----------------------|                                    |finer_lod_width|
void TemporalEncoder::temporalDecodeBrick(const uint32_t *brick_encoding, const uint32_t brick_encoding_length,
                                          const uint32_t *brick_detail_encoding,
                                          const uint32_t brick_detail_encoding_length,
                                          uint32_t *output_brick, glm::uvec3 valid_brick_size, int inv_lod,
                                          std::vector<uint32_t> *prev_brick, bool temporal_compressed, const uint32_t frame, const uint32_t brick_idx) const {
    assert(m_rans_initialized);
    assert(prev_brick->size() == static_cast<size_t>(std::floor(m_brick_size * m_brick_size * m_brick_size) * 8.f / 7.f) && "Prev Brick size is wrong, prev bricks includes all LODS not just the finest one.");

    // the palette starts at the end of the encoding block
    uint32_t paletteE = brick_encoding_length - 1u;
    const uint32_t *brick_palette = brick_encoding;

    // first: read the header (= first header entry is the start positions of the inv. LoD 0)
    uint32_t lod_count = getLodCountPerBrick();
    ReadState readState = {.idxE = brick_encoding[0], .in_detail_lod = false};

    // idxE counts in bytes for rANS state instead of number of 8 bit entries
    // readState.idxE = (readState.idxE / 8) * 4; -> already in bytes
    if (!m_use_temporal_rans || isKeyFrame(frame))
        m_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);
    else
        m_temporal_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);

    uint32_t index_step = m_brick_size * m_brick_size * m_brick_size;
    uint32_t lod_width = m_brick_size;
    uint32_t parent_value = INVALID;
    // index of all children with the same coarser parent element, in 0 - 7, used for parent_value and neighbor-lookup index

    uint32_t lod_start = prev_brick->size(); // -1. Subtract 1 later in the loop for consistency reasons;
    uint32_t parent_lod_start;
    // first, set the whole brick to INVALID, so we know later which elements and LOD blocks were already processed
    for (uint32_t i = 0; i < static_cast<size_t>(std::floor(m_brick_size * m_brick_size * m_brick_size * 8.f / 7.f)); i++)
        output_brick[i] = INVALID;

    for (int lod = 0; lod <= inv_lod; lod++) {
        parent_lod_start = lod_start;
        uint32_t lod_dim = (m_brick_size / lod_width);
        lod_start -= lod_dim * lod_dim * lod_dim;
        // check if we ran into the detail layer and change the readState accordingly
        if (lod == lod_count - 1) {
            readState.in_detail_lod = true;
            if (!m_use_temporal_rans || isKeyFrame(frame)) {
                if (m_separate_detail) {
                    // we now read from the separated detail encoding buffer
                    brick_encoding = brick_detail_encoding;
                    readState.idxE = 0u;
                    m_detail_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);
                } else {
                    // Read the lod start from the brick header to start reading at the right encoding buffer index.
                    // We have to start at a fully padded uint32, because we switch the rANS decoder.
                    // readState.idxE = (brick_encoding[lod] / 8) * 4;
                    readState.idxE = brick_encoding[lod];
                    m_detail_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);
                }
            } else {
                if (m_separate_detail) {
                    Logger(Warn) << "separate detail with temporal compression currently not tested";
                    // we now read from the separated detail encoding buffer
                    brick_encoding = brick_detail_encoding;
                    readState.idxE = 0u;
                    m_temporal_detail_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);
                } else {
                    // Read the lod start from the brick header to start reading at the right encoding buffer index.
                    // We have to start at a fully padded uint32, because we switch the rANS decoder.
                    // readState.idxE = (brick_encoding[lod] / 8) * 4;
                    readState.idxE = brick_encoding[lod];
                    m_temporal_detail_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);
                }
            }
        }

        for (uint32_t i = 0; i < m_brick_size * m_brick_size * m_brick_size; i += index_step) {
            uint32_t current_idx = lod_start + indexOfBrickPos(enumBrickPos(i) / lod_width);

            // every 8th element (we span 2*2*2=8 elements of the coarse LOD above), we fetch the new parent
            uint32_t child_index = (i % (index_step * 8)) / index_step;
            if (lod > 0 && i % (index_step * 8) == 0) {

                // if this subtree is already filled (because in a previous LOD we had a STOP_BIT_BYTE for this area), the last element of this block is set and we can skip it
                if (output_brick[lod_start + indexOfBrickPos(enumBrickPos(i + (index_step * 7)) / lod_width)] != INVALID) {
                    i += (index_step * 7);
                    continue;
                }

                parent_value = output_brick[parent_lod_start + indexOfBrickPos(enumBrickPos(i) / (lod_width * 2))];
                assert(parent_value != INVALID && "parent element in brick was not set in previous LOD!");
            }

            // get the next operation and apply it (either progress in the current RLE or read the next entry)
            uint32_t operation = readNextLodOperationFromEncoding(brick_encoding, readState, frame);

            uint32_t operation_lsb = operation & ~(STOP_BIT_BYTE | TEMPORAL_STOP_BIT_BYTE | TEMPORAL_DELTA_BITS); // extract operation bits w/o (TEMPORAL) STOP BIT set and possible deltas
            if (operation_lsb == PARENT)
                output_brick[current_idx] = parent_value;
            else if (operation_lsb == NEIGHBOR_X)
                output_brick[current_idx] = valueOfNeighbor(output_brick + lod_start, output_brick + parent_lod_start, enumBrickPos(i), child_index, lod_width, m_brick_size, 0);
            else if (operation_lsb == NEIGHBOR_Y)
                output_brick[current_idx] = valueOfNeighbor(output_brick + lod_start, output_brick + parent_lod_start, enumBrickPos(i), child_index, lod_width, m_brick_size, 1);
            else if (operation_lsb == NEIGHBOR_Z)
                output_brick[current_idx] = valueOfNeighbor(output_brick + lod_start, output_brick + parent_lod_start, enumBrickPos(i), child_index, lod_width, m_brick_size, 2);
            else if (operation_lsb == PALETTE_ADV) { // read palette entry and advance palette pointer to the next entry
                output_brick[current_idx] = brick_palette[paletteE--];
            } else if (operation_lsb == PALETTE_LAST) {
                output_brick[current_idx] = brick_palette[paletteE + 1];
            } else if (operation_lsb == TEMPORAL_LAST) {
                auto prev_brick_idx = lod_start + indexOfBrickPos(enumBrickPos(i) / lod_width);
                assert(glm::bitfieldExtract(prev_brick->at(prev_brick_idx), 31, 1) != (frame & 1u) && "Broken temporal Bit. The entry may have already been overwritten by the current frame.");
                output_brick[current_idx] = prev_brick->at(prev_brick_idx) & ~(1u << 31);
            } else if (operation_lsb == TEMPORAL_NEIGHBOR_X)
                output_brick[current_idx] = valueOfNeighborTemporal(prev_brick->data() + lod_start, enumBrickPos(i), child_index, lod_width, valid_brick_size, 0, frame);
            else if (operation_lsb == TEMPORAL_NEIGHBOR_Y)
                output_brick[current_idx] = valueOfNeighborTemporal(prev_brick->data() + lod_start, enumBrickPos(i), child_index, lod_width, valid_brick_size, 1, frame);
            else if (operation_lsb == TEMPORAL_NEIGHBOR_Z)
                output_brick[current_idx] = valueOfNeighborTemporal(prev_brick->data() + lod_start, enumBrickPos(i), child_index, lod_width, valid_brick_size, 2, frame);
            else if (operation_lsb == TEMPORAL_DELTA_X) {
                auto delta = glm::bitfieldExtract(operation, 4, 2);
                output_brick[current_idx] = valueOfNeighborTemporal(prev_brick->data() + lod_start, enumBrickPos(i), child_index, lod_width, valid_brick_size, 0, frame, delta + 2u);
            } else if (operation_lsb == TEMPORAL_DELTA_Y) {
                auto delta = glm::bitfieldExtract(operation, 4, 2);
                output_brick[current_idx] = valueOfNeighborTemporal(prev_brick->data() + lod_start, enumBrickPos(i), child_index, lod_width, valid_brick_size, 1, frame, delta + 2u);
            } else if (operation_lsb == TEMPORAL_DELTA_Z) {
                auto delta = glm::bitfieldExtract(operation, 4, 2);
                output_brick[current_idx] = valueOfNeighborTemporal(prev_brick->data() + lod_start, enumBrickPos(i), child_index, lod_width, valid_brick_size, 2, frame, delta + 2u);
            } else if (operation_lsb == PALETTE_D) {
                uint32_t palette_delta = 0u;
                if (m_op_mask & OP_USE_OLD_PAL_D_BIT) {
                    palette_delta = readNextLodOperationFromEncoding(brick_encoding, readState, frame);
                } else {
                    while (true) {
                        const uint32_t next_delta_bits = readNextLodOperationFromEncoding(brick_encoding, readState, frame);
                        // 3 LSB are the next three bits of the
                        palette_delta = (palette_delta << 3u) | (next_delta_bits & 7u);
                        if ((next_delta_bits & 8u) == 0u)
                            break;
                    }
                }
                output_brick[current_idx] = brick_palette[paletteE + palette_delta + 2u];
            } else
                assert(false && "unrecognized compression operation");

            // stop traversal: fill all other parts of the brick with this value
            if ((operation & STOP_BIT_BYTE) > 0u) {
                // fill the whole subtree with the parent value
                copyBrickTemporal(output_brick, prev_brick, lod_start, lod, inv_lod, lod_width, index_step, i, frame, false, output_brick[current_idx]);

            // stop traversal: fill all other parts of the brick with the values from the previous time step
            } else if ((operation & TEMPORAL_STOP_BIT_BYTE) > 0u) {
                copyBrickTemporal(output_brick, prev_brick, lod_start, lod, inv_lod, lod_width, index_step, i, frame);
            }

            assert(output_brick[current_idx] != INVALID && "Set output element brick to forbidden magic value INVALID!");
            prev_brick->at(current_idx) = glm::bitfieldInsert(output_brick[current_idx], (frame & 1u), 31, 1);
        }

        // move to the next LOD block with half the block width and an eight of the index_step respectively
        index_step /= 8;
        lod_width /= 2;
    }
}

void TemporalEncoder::decodeOperationsBrick(const uint32_t *brick_encoding, const uint32_t brick_encoding_length, const uint32_t *brick_detail_encoding,
                                            const uint32_t brick_detail_encoding_length, uint32_t *output_brick, glm::uvec3 valid_brick_size, int inv_lod, uint32_t frame) const {
    assert(m_rans_initialized);

    // first: read the header (= first header entry is the start positions of the inv. LoD 0)
    uint32_t lod_count = getLodCountPerBrick();
    ReadState readState = {.idxE = brick_encoding[0], .in_detail_lod = false};

    // idxE counts in bytes for rANS state instead of number of 8 bit entries
    // readState.idxE = (readState.idxE / 8) * 4; -> already in bytes
    if (!m_use_temporal_rans || isKeyFrame(frame))
        m_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);
    else
        m_temporal_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);

    uint32_t index_step = m_brick_size * m_brick_size * m_brick_size;
    uint32_t lod_width = m_brick_size;

    // first, set the whole brick to INVALID, so we know later which elements were already processed
    for (uint32_t i = 0; i < m_brick_size * m_brick_size * m_brick_size; i++)
        output_brick[i] = INVALID;

    for (int lod = 0; lod <= inv_lod; lod++) {
        // check if we ran into the detail layer and change the readState accordingly
        if (lod == lod_count - 1) {
            readState.in_detail_lod = true;
            if (!m_use_temporal_rans || isKeyFrame(frame)) {
                if (m_separate_detail) {
                    // we now read from the separated detail encoding buffer
                    brick_encoding = brick_detail_encoding;
                    readState.idxE = 0u;
                    m_detail_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);
                } else {
                    // Read the lod start from the brick header to start reading at the right encoding buffer index.
                    // We have to start at a fully padded uint32, because we switch the rANS decoder.
                    // readState.idxE = (brick_encoding[lod] / 8) * 4;
                    readState.idxE = brick_encoding[lod];
                    m_detail_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);
                }
            } else {
                if (m_separate_detail) {
                    Logger(Warn) << "separate detail with temporal compression currently not tested";
                    // we now read from the separated detail encoding buffer
                    brick_encoding = brick_detail_encoding;
                    readState.idxE = 0u;
                    m_temporal_detail_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);
                } else {
                    // Read the lod start from the brick header to start reading at the right encoding buffer index.
                    // We have to start at a fully padded uint32, because we switch the rANS decoder.
                    // readState.idxE = (brick_encoding[lod] / 8) * 4;
                    readState.idxE = brick_encoding[lod];
                    m_temporal_detail_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);
                }
            }
        }

        for (uint32_t i = 0; i < m_brick_size * m_brick_size * m_brick_size; i += index_step) {
            // every 8th element (we span 2*2*2=8 elements of the coarse LOD above), we fetch the new parent
            if (lod > 0 && i % (index_step * 8) == 0) {

                // if this subtree is already filled (because in a previous LOD we had a STOP_BIT_BYTE for this area), the last element of this block is set and we can skip it
                if (output_brick[i + (index_step * 7)] != INVALID) {
                    // copy STOP bit value to first entry of this brick -> the STOP bit values should be present in the hole brick after the lod in which the STOP bit was set
                    // otherwise the operation which was used to decode the voxel at the same lod level, in which the STOP bit was set, is present in the visualisation on all lod levels.
                    output_brick[i] = output_brick[i + index_step];
                    i += (index_step * 7);
                    continue;
                }
            }

            // get the next operation and apply it (either progress in the current RLE or read the next entry)
            uint32_t operation = readNextLodOperationFromEncoding(brick_encoding, readState, frame);

            uint32_t operation_lsb = operation & ~(STOP_BIT_BYTE | TEMPORAL_STOP_BIT_BYTE | TEMPORAL_DELTA_BITS); // extract operation bits w/o STOP BIT set
            // need to read all operations that were encoded for palette delta
            if (operation_lsb == PALETTE_D) {
                if (m_op_mask & OP_USE_OLD_PAL_D_BIT) {
                    readNextLodOperationFromEncoding(brick_encoding, readState, frame);
                } else {
                    while (true) {
                        const uint32_t next_delta_bits = readNextLodOperationFromEncoding(brick_encoding, readState, frame);
                        if ((next_delta_bits & 8u) == 0u)
                            break;
                    }
                }
            } else
                // do nothing if operation do not need to read more operations
                int dummy;

            // stop traversal: fill all other parts of the brick with the operation value WITH stop bit
            if ((operation & STOP_BIT_BYTE) > 0u) {
                // fill the whole subtree with the operation value including the stop bit
                for (uint32_t n = i; n < i + index_step; n++) {
                    output_brick[n] = STOP_BIT_BYTE;
                }
            } else if ((operation & TEMPORAL_STOP_BIT_BYTE) > 0u) {
                // fill the whole subtree with the operation value including the stop bit
                for (uint32_t n = i + 1; n < i + index_step; n++) {
                    output_brick[n] = TEMPORAL_STOP_BIT_BYTE;
                }
            }
            output_brick[i] = operation & ~(STOP_BIT_BYTE | TEMPORAL_STOP_BIT_BYTE); // write temporal delta bits here and catch the different deltas in the visualization
        }
        // move to the next LOD block with half the block width and an eight of the index_step respectively
        index_step /= 8;
        lod_width /= 2;
    }
}

void TemporalEncoder::decodeTimeStepBitBrick(const uint32_t *brick_encoding, const uint32_t brick_encoding_length, const uint32_t *brick_detail_encoding,
                                             const uint32_t brick_detail_encoding_length, uint32_t *output_brick, glm::uvec3 valid_brick_size, int inv_lod, std::vector<uint32_t> *prev_brick, const uint32_t frame) const {
    assert(m_rans_initialized);

    // first, set the whole brick to INVALID, so we know later which elements were already processed
    for (uint32_t i = 0; i < m_brick_size * m_brick_size * m_brick_size; i++)
        output_brick[i] = glm::bitfieldInsert(INVALID, 1u - (frame & 1u), 31, 1);

    // lod_dim = m_brick_size / lod_width (for lod 5 this is equal to 1)
    // lod_dim_i = (m_brick_size / (lod_width_5 (=m_brick_size) / 2^i)) = 2^i
    // lod_start is reduced in every iteration by lod_dim_i^3 -> total_reduction_i = 2^(3*i) = (2^(3*n)-1) / 7
    // shift by + 1 for inv_lod because for inv_lod 0 (target_lod = 5) the reduction should be 1 not 0
    auto lod_start = prev_brick->size() - ((1u << (3 * (inv_lod + 1))) - 1) / 7;
    auto lod_width = m_brick_size / (1u << inv_lod);
    auto index_step = lod_width * lod_width * lod_width;
    auto finest_lod_start = prev_brick->size() - ((1u << (3 * (getLodCountPerBrick() - 1 + 1))) - 1) / 7; // = 0
    auto finest_lod_width = m_brick_size / (1u << (getLodCountPerBrick() - 1)); // = 1

    for (uint32_t i = 0; i < m_brick_size * m_brick_size * m_brick_size; i += index_step) {
        output_brick[i] = prev_brick->at(lod_start + indexOfBrickPos(enumBrickPos(i) / lod_width)) & (1u << 31);

        auto last_idx_of_child = finest_lod_start + indexOfBrickPos(enumBrickPos(i) / finest_lod_width);
        auto test = glm::bitfieldExtract(prev_brick->at(last_idx_of_child), 31, 1);
        if (inv_lod < getLodCountPerBrick() - 1 && glm::bitfieldExtract(prev_brick->at(last_idx_of_child), 31, 1) == (frame & 1u)) {
            for (uint32_t j = i; j < i + index_step; j++)
                // index here should equal to j (0 + indexOfBrickPos(enumBrickPos(j) / 1u)
                output_brick[j] = prev_brick->at(last_idx_of_child) & (1u << 31);
        }
    }
}

void TemporalEncoder::decodeBrickWithDebugEncoding(const uint32_t *brick_encoding, const uint32_t brick_encoding_length,
                                                   const uint32_t *brick_detail_encoding,
                                                   const uint32_t brick_detail_encoding_length,
                                                   uint32_t *output_brick, uint32_t *output_encoding,
                                                   std::vector<glm::uvec4> *output_palette, glm::uvec3 valid_brick_size,
                                                   int inv_lod) const {

    Logger(Warn) << "decodeBrickWithDebugEncoding currently for the temporal case not supported";
    return;
    uint32_t frame = 0;
    assert(m_rans_initialized);

    // the palette starts at the end of the encoding block
    uint32_t paletteE = brick_encoding_length - 1u;
    const uint32_t *brick_palette = brick_encoding;

    // first: read the header (= first header entry is the start positions of the inv. LoD 0)
    uint32_t lod_count = getLodCountPerBrick();
    ReadState readState = {.idxE = brick_encoding[0], .in_detail_lod = false};

    // idxE counts in bytes for rANS state instead of number of 4 bit entries
    readState.idxE = readState.idxE;
    m_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);

    uint32_t index_step = m_brick_size * m_brick_size * m_brick_size;
    uint32_t lod_width = m_brick_size;
    uint32_t parent_value = INVALID;
    // index of all children with the same coarser parent element, in 0 - 7, used for parent_value and neighbor-lookup index

    // first, set the whole brick to INVALID, so we know later which elements and LOD blocks were already processed
    for (uint32_t i = 0; i < m_brick_size * m_brick_size * m_brick_size; i++) {
        output_brick[i] = INVALID;
        output_encoding[i] = INVALID;
    }
    if (output_palette) {
        output_palette->resize(inv_lod + 2, glm::uvec4(0u));
    }
    std::map<uint32_t, uint32_t> output_palette_duplicates;

    for (int lod = 0; lod <= inv_lod; lod++) {

        if (output_palette)
            output_palette->at(lod) = glm::uvec4(output_palette->size());

        // check if we ran into the detail layer and change the readState accordingly
        if (lod == lod_count - 1) {
            readState.in_detail_lod = true;
            if (m_separate_detail) {
                // we now read from the separated detail encoding buffer
                brick_encoding = brick_detail_encoding;
                readState.idxE = 0u;
                m_detail_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);
            } else {
                // Read the lod start from the brick header to start reading at the right encoding buffer index.
                // We have to start at a fully padded uint32, because we switch the rANS decoder.
                readState.idxE = brick_encoding[lod];
                m_detail_rans.itr_initDecoding(readState.rans_state, readState.idxE, brick_encoding);
            }
        }

        for (uint32_t i = 0; i < m_brick_size * m_brick_size * m_brick_size; i += index_step) {
            // if a grid node is completely outside the volume (i.e. it's first element is not within the volume) we skip it as it won't have any entries in the encoding
            if (glm::any(glm::greaterThanEqual(enumBrickPos(i), valid_brick_size)))
                continue;

            // every 8th element (we span 2*2*2=8 elements of the coarse LOD above), we fetch the new parent
            uint32_t child_index = (i % (index_step * 8)) / index_step;
            if (lod > 0 && i % (index_step * 8) == 0) {

                // if this subtree is already filled (because in a previous LOD we had a STOP_BIT_BYTE for this area), the last element of this block is set and we can skip it
                if (output_brick[i + (index_step * 7)] != INVALID) {
                    output_encoding[i] = INVALID;
                    i += (index_step * 7);
                    continue;
                }

                parent_value = output_brick[i];
                assert(parent_value != INVALID && "parent element in brick was not set in previous LOD!");
            }

            // get the next operation and apply it (either progress in the current RLE or read the next entry)
            uint32_t operation = readNextLodOperationFromEncoding(brick_encoding, readState, frame);
            output_encoding[i] = operation;

            uint32_t operation_lsb = operation & ~STOP_BIT_BYTE; // extract operation bits w/o STOP BIT set
            if (operation_lsb == PARENT)
                output_brick[i] = parent_value;
            else if (operation_lsb == NEIGHBOR_X)
                output_brick[i] = valueOfNeighbor(output_brick, output_brick, enumBrickPos(i), child_index, lod_width, m_brick_size, 0);
            else if (operation_lsb == NEIGHBOR_Y)
                output_brick[i] = valueOfNeighbor(output_brick, output_brick, enumBrickPos(i), child_index, lod_width, m_brick_size, 1);
            else if (operation_lsb == NEIGHBOR_Z)
                output_brick[i] = valueOfNeighbor(output_brick, output_brick, enumBrickPos(i), child_index, lod_width, m_brick_size, 2);
            else if (operation_lsb == PALETTE_ADV) { // read palette entry and advance palette pointer to the next entry
                output_brick[i] = brick_palette[paletteE--];
                if (output_palette) {
                    auto value = output_brick[i];
                    if (!output_palette_duplicates.contains(value)) {
                        output_palette_duplicates[value] = 0u;
                    }
                    output_palette->push_back(glm::uvec4{value, lod, i, output_palette_duplicates[value]});
                    output_palette_duplicates[value]++;
                }
            } else if (operation_lsb == PALETTE_LAST) {
                output_brick[i] = brick_palette[paletteE + 1];
            } else if (operation_lsb == PALETTE_D) {
                uint32_t palette_delta = 0u;
                if (m_op_mask & OP_USE_OLD_PAL_D_BIT) {
                    palette_delta = readNextLodOperationFromEncoding(brick_encoding, readState, frame);
                } else {
                    while (true) {
                        uint32_t next_delta_bits = readNextLodOperationFromEncoding(brick_encoding, readState, frame);
                        // 3 LSB are the next three bits of the
                        palette_delta = (palette_delta << 3u) | (next_delta_bits & 7u);
                        if ((next_delta_bits & 8u) == 0u)
                            break;
                    }
                }
                output_brick[i] = brick_palette[paletteE + palette_delta + 2u];
            } else
                assert(false && "unrecognized compression operation");

            // stop traversal: fill all other parts of the brick with this value
            if ((operation & STOP_BIT_BYTE) > 0u) {
                // fill the whole subtree with the parent value
                for (uint32_t n = i; n < i + index_step; n++) {
                    output_brick[n] = output_brick[i];
                }
            }

            assert(output_brick[i] != INVALID && "Set output element brick to forbidden magic value INVALID!");
        }

        // move to the next LOD block with half the block width and an eight of the index_step respectively
        index_step /= 8;
        lod_width /= 2;
    }

    // last dummy size element for palette lod starts
    if (output_palette)
        output_palette->at(inv_lod + 1) = glm::uvec4(output_palette->size());
}

void TemporalEncoder::freqEncodeBrick(const std::vector<uint32_t> &volume, size_t *brick_freq, glm::uvec3 start,
                                      glm::uvec3 volume_dim, bool detail_freq, const std::vector<uint32_t> &prev_volume, const uint32_t frame, glm::uvec4 *brick_keyframe_freq) const {
    std::vector<uint32_t> palette;
    palette.reserve(RANS_ALPHABET_SIZE_BYTE * 2u);
    glm::uvec3 volume_pos, brick_pos;

    const uint32_t lod_count = getLodCountPerBrick();

    // we need to keep track of the current brick status from coarsest to finest level to determine the right operations
    // basically do an implicit decoding while we're encoding
    uint32_t parent_value;
    uint32_t value;
    uint32_t child_index; // index of all children with the same coarser parent element, in 0 - 7, used for parent_value and neighbor-lookup index
    uint32_t d;

    // remove temporal bits for encoding a keyframe
    uint32_t op_mask_copy = m_op_mask;
    if (isKeyFrame(frame))
        op_mask_copy &= ~OP_TEMPORAL_BITS;

    // construct the multigrid on this brick that we want to represent in this encoding
    std::vector<MultiGridNode> multigrid, multigrid_prev;
    if (op_mask_copy & OP_TEMPORAL_BITS && frame > 0u)
        VolumeCompressionBase::constructMultiGrid(multigrid_prev, prev_volume, volume_dim, start, m_brick_size,
                                                   op_mask_copy & OP_STOP_BIT, true);
    VolumeCompressionBase::constructMultiGrid(multigrid, volume, volume_dim, start, m_brick_size, op_mask_copy & OP_STOP_BIT,
                                              false, multigrid_prev, op_mask_copy & OP_TEMPORAL_STOP_BIT);

    // we start with the coarsest LOD, which is always a PALETTE_ADV of the max occuring value in the whole brick
    // we handle this here because it allows us to skip some special handling (for example checking if the palette is empty) in the following loop
    // in theory, we could start with a finer level here too and skip the first levels (= Carsten's original idea)
    uint32_t muligrid_lod_start = multigrid.size() - 1;
    if (multigrid[muligrid_lod_start].constant_subregion) {
        brick_keyframe_freq->x += (std::pow(8, lod_count - 1) - 1) / 7.f;
        brick_keyframe_freq->z += std::pow(8, lod_count - 1);
        brick_freq[PALETTE_ADV | STOP_BIT_BYTE]++;
    } else if (multigrid[muligrid_lod_start].temporal_equal_subregions) {
        brick_keyframe_freq->y += (std::pow(8, lod_count - 1) - 1) / 7.f;
        brick_keyframe_freq->w += std::pow(8, lod_count - 1);
        brick_freq[PALETTE_ADV | TEMPORAL_STOP_BIT_BYTE]++;
    } else {
        brick_keyframe_freq->x++;
        brick_freq[PALETTE_ADV]++;
    }
    palette.push_back(multigrid[muligrid_lod_start].label);

    // now we iteratively refine from coarse (8 elements in the brick) to finest (brick_size^3 elements in the brick) levels
    uint32_t current_inv_lod = 1u;
    for (uint32_t lod_width = m_brick_size / 2u; lod_width > 0u; lod_width /= 2u) {
        // in the multigrid, LODs are ordered from finest to coarsest, so we have to go through them in reverse.
        uint32_t lod_dim = (m_brick_size / lod_width);
        uint32_t parent_multigrid_lod_start = muligrid_lod_start;
        muligrid_lod_start -= lod_dim * lod_dim * lod_dim;

        int current_lod_palette = 0;

        for (uint32_t i = 0; i < m_brick_size * m_brick_size * m_brick_size; i += lod_width * lod_width * lod_width) {
            // we don't store any operations for grid nodes that would lie completely outside the volume
            // if this is problematic, and we would like to always handle a full brick, we could output anything here and thus just write STOP_BIT_BYTE.
            brick_pos = enumBrickPos(i);
            volume_pos = start + brick_pos;
            if (glm::any(glm::greaterThanEqual(volume_pos, volume_dim)))
                continue;

            // every 8th element (we span 2*2*2=8 elements of the coarse LOD above), we fetch the new parent
            child_index = (i % (lod_width * lod_width * lod_width * 8)) / (lod_width * lod_width * lod_width);
            if (child_index == 0) {
                // if this subtree is already filled (because in a previous LOD we set a STOP_BIT_BYTE for this area), the last element of this block is set and we can skip it
                // note that this will also happen if this LOD block lies completely outside the volume because some parent would've been set to STOP_BIT_BYTE earlier
                // our parent spanned 8 elements of this finer current level, so we need to look at the element 7 indices further
                if ((op_mask_copy & OP_STOP_BIT) && multigrid[parent_multigrid_lod_start + voxel_pos2idx(brick_pos / lod_width / 2u, glm::uvec3(lod_dim / 2u))]
                                                     .constant_subregion ||
                    (op_mask_copy & OP_TEMPORAL_STOP_BIT) && multigrid[parent_multigrid_lod_start + voxel_pos2idx(brick_pos / lod_width / 2u, glm::uvec3(lod_dim / 2u))]
                                                     .temporal_equal_subregions ) {
                    i += (lod_width * lod_width * lod_width * 7);
                    continue;
                }
                parent_value = multigrid[parent_multigrid_lod_start +
                                         voxel_pos2idx(brick_pos / lod_width / 2u, glm::uvec3(lod_dim / 2u))]
                                   .label;
                assert(parent_value != INVALID && "parent element in brick was not set in previous LOD!");
            }

            value = multigrid[muligrid_lod_start + voxel_pos2idx(brick_pos / lod_width, glm::uvec3(lod_dim))].label;
            assert(value != INVALID && "Original volume mustn't contain the INVALID magic value!");

            uint32_t operation = 0u;
            // if the whole subtree from here has this parent_value, we can set a stop sign and fill the whole brick area of the subtree
            // note that grid nodes outside the volume are by definition also homogeneous
            if ((op_mask_copy & OP_STOP_BIT) && lod_width >= 1 && multigrid[muligrid_lod_start + voxel_pos2idx(brick_pos / lod_width, glm::uvec3(lod_dim))].constant_subregion) {
                operation = STOP_BIT_BYTE;
                brick_keyframe_freq->x += ((1u << 3 * (lod_count - 1)) - (1u << 3 * (current_inv_lod + 1))) / (7.f * (1u << 3 * (current_inv_lod)));
                brick_keyframe_freq->z += 1u << 3 * (lod_count - 1 - current_inv_lod);
            } else if ((op_mask_copy & OP_TEMPORAL_STOP_BIT) && lod_width >= 1 && multigrid[muligrid_lod_start + voxel_pos2idx(brick_pos / lod_width, glm::uvec3(lod_dim))].temporal_equal_subregions) {
                operation = TEMPORAL_STOP_BIT_BYTE;
                brick_keyframe_freq->y += ((1u << 3 * (lod_count - 1)) - (1u << 3 * (current_inv_lod + 1))) / (7.f * (1u << 3 * (current_inv_lod)));
                brick_keyframe_freq->w += 1u << 3 * (lod_count - 1 - current_inv_lod);
            }

            bool is_temp_op = false;
            // determine operation for the next entry
            [[likely]]
            if ((op_mask_copy & OP_PARENT_BIT) && value == parent_value)
                operation |= PARENT;
            else if ((op_mask_copy & OP_NEIGHBORX_BIT) && valueOfNeighbor(multigrid.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, m_brick_size, 0) == value)
                operation |= NEIGHBOR_X;
            else if ((op_mask_copy & OP_NEIGHBORY_BIT) && valueOfNeighbor(multigrid.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, m_brick_size, 1) == value)
                operation |= NEIGHBOR_Y;
            else if ((op_mask_copy & OP_NEIGHBORZ_BIT) && valueOfNeighbor(multigrid.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, m_brick_size, 2) == value)
                operation |= NEIGHBOR_Z;
            else if ((op_mask_copy & OP_PALETTE_LAST_BIT) && palette.back() == value)
                operation |= PALETTE_LAST;
            else if ((op_mask_copy & OP_TEMPORAL_LAST_BIT) && isIdxTemporalValid(brick_pos, 1u) && value == multigrid_prev[muligrid_lod_start + voxel_pos2idx(brick_pos / lod_width, glm::uvec3(lod_dim))].label) {
                operation |= TEMPORAL_LAST;
                is_temp_op = true;
            } else if ((op_mask_copy & OP_TEMPORAL_NEIGHBORX_BIT) && valueOfNeighborTemporal(multigrid.data() + muligrid_lod_start, multigrid_prev.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, lod_width, volume_dim, start, 0, m_brick_size, current_inv_lod == lod_count - 1u) == value) {
                operation |= TEMPORAL_NEIGHBOR_X;
                is_temp_op = true;
            } else if ((op_mask_copy & OP_TEMPORAL_NEIGHBORY_BIT) && valueOfNeighborTemporal(multigrid.data() + muligrid_lod_start, multigrid_prev.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, lod_width, volume_dim, start, 1, m_brick_size, current_inv_lod == lod_count - 1u) == value) {
                operation |= TEMPORAL_NEIGHBOR_Y;
                is_temp_op = true;
            } else if ((op_mask_copy & OP_TEMPORAL_NEIGHBORZ_BIT) && valueOfNeighborTemporal(multigrid.data() + muligrid_lod_start, multigrid_prev.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, lod_width, volume_dim, start, 2, m_brick_size, current_inv_lod == lod_count - 1u) == value) {
                operation |= TEMPORAL_NEIGHBOR_Z;
                is_temp_op = true;
            } else if ((op_mask_copy & OP_TEMPORAL_DELTA_X_BIT) && (d = compareWithValueOfNeighborDeltaTemporal(multigrid.data() + muligrid_lod_start, multigrid_prev.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, lod_width, volume_dim, start, 0, value), d > 0)) {
                operation |= TEMPORAL_DELTA_X;
                operation |= (d - 2u) << 4;
                is_temp_op = true;
            } else if ((op_mask_copy & OP_TEMPORAL_DELTA_Y_BIT) && (d = compareWithValueOfNeighborDeltaTemporal(multigrid.data() + muligrid_lod_start, multigrid_prev.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, lod_width, volume_dim, start, 1, value), d > 0)) {
                operation |= TEMPORAL_DELTA_Y;
                operation |= (d - 2u) << 4;
                is_temp_op = true;
            } else if ((op_mask_copy & OP_TEMPORAL_DELTA_Z_BIT) && (d = compareWithValueOfNeighborDeltaTemporal(multigrid.data() + muligrid_lod_start, multigrid_prev.data() + muligrid_lod_start, multigrid.data() + parent_multigrid_lod_start, brick_pos / lod_width, child_index, lod_dim, lod_width, volume_dim, start, 2, value), d > 0)) {
                operation |= TEMPORAL_DELTA_Z;
                operation |= (d - 2u) << 4;
                is_temp_op = true;
            }
            else {
                uint32_t palette_delta = static_cast<uint32_t>(std::find(palette.rbegin(), palette.rend(), value) - palette.rbegin());
                if ((op_mask_copy & OP_PALETTE_D_BIT) && palette_delta < palette.size() && palette_delta <= MAX_PALETTE_DELTA_DISTANCE) {
                    assert(palette.at(palette.size() - palette_delta - 1u) == value && "palette label does not fit for delta");
                    assert(palette_delta > 0u && "palette delta 0 should've been caught by the palette_last value!");

                    if (op_mask_copy & OP_USE_OLD_PAL_D_BIT) {
                        // the old mode stores only one single 4 bit element for the delta: 0 < palette_delta < 17u
                        if (palette_delta < 17u) {
                            if (detail_freq && (current_inv_lod == lod_count - 1u))
                                brick_freq[RANS_ALPHABET_SIZE_BYTE + (operation | PALETTE_D)]++;
                            else
                                brick_freq[(operation | PALETTE_D)]++;
                            // "0" case is already handled by PALETTE_LAST, so we only consider case 1 to 16 in 4 bits
                            operation = palette_delta - 1u;
                        } else {
                            // otherwise, add a new palette entry
                            palette.push_back(value);
                            operation |= PALETTE_ADV;
                        }
                    } else {
                        palette_delta--;                                                     // the "0" case is already handled by PALETTE_LAST. Only consider cases 1 ... MAX_PALETTE_DELTA_DISTANCE
                        int palette_delta_shift = (glm::findMSB(palette_delta) / 3 + 1) * 3; // start one after the MSB 3 bit package
                        // the operation stream will consist of
                        // [PALETTE_D | STOP_BIT_BYTE] [CONTINUE_DELTA_BIT][DELTA 1st 3 MSB] [CONTINUE_DELTA_BIT][DELTA 2nd 3 MSB] ...
                        operation |= PALETTE_D;
                        do {
                            if (detail_freq && (current_inv_lod == lod_count - 1u))
                                brick_freq[RANS_ALPHABET_SIZE_BYTE + operation]++;
                            else
                                brick_freq[operation]++;
                            palette_delta_shift -= 3;                                // move over to next three bits
                            operation = (palette_delta >> palette_delta_shift) & 7u; // write the next 3 most-significant bits of delta
                            operation |= (palette_delta_shift > 0u ? 8u : 0u);       // set the 4th MSB of this entry if delta has bits remaining
                        } while (palette_delta_shift > 0u);
                    }
                } else { // if nothing helps, we add a completely new palette entry
                    current_lod_palette++;
                    palette.push_back(value);
                    operation |= PALETTE_ADV;
                }
            }
            assert(operation < RANS_ALPHABET_SIZE_BYTE && "we only allow writing 256 bit operations!");
            if (detail_freq && (current_inv_lod == lod_count - 1u)) {
                brick_freq[RANS_ALPHABET_SIZE_BYTE + operation]++;
                if (is_temp_op)
                    brick_keyframe_freq->w++;
                else
                    brick_keyframe_freq->z++;
            } else {
                brick_freq[operation]++;
                if (is_temp_op)
                    brick_keyframe_freq->y++;
                else
                    brick_keyframe_freq->x++;
            }
            assert(value != INVALID);
        }
        current_inv_lod++;
    }
}

uint32_t TemporalEncoder::readNextLodOperationFromEncoding(const uint32_t *brick_encoding, ReadState &state, uint32_t frame) const {
    const RANSByte *rans = (!m_use_temporal_rans || isKeyFrame(frame)) ? (state.in_detail_lod ? &m_detail_rans : &m_rans) : (state.in_detail_lod ? &m_temporal_detail_rans : &m_temporal_rans);
    return rans->itr_nextSymbol(state.rans_state, state.idxE, brick_encoding);
}

} // namespace volcanite
