//  Copyright (C) 2024, Fabian Schiekel and Max Piochowiak, Karlsruhe Institute of Technology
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

#ifndef RANGE_ANS_DECODER_GLSL
#define RANGE_ANS_DECODER_GLSL

#include "volcanite/compression/csgv_utils.glsl"
#include "volcanite/compression/rans.glsl"

/// This Decoder corresponds to the encoding from ../../../../include/volcanite/compression/encoder/RangeANSEncoder.hpp
/// Supported configuration compile time defines:

#if ENCODING_MODE != DOUBLE_TABLE_RANS_ENC
    #error "expected DOUBLE_TABLE_RANS_ENC encoding mode"
#endif

#ifndef TEMPORAL_COMPRESSION_BYTE
    #error "TEMPORAL_COMPRESSION_BYTE needs to be set"
#endif

#ifdef TEMPORAL_COMPRESSION_NIBBLE
    #error "TEMPORAL_COMPRESSION_NIBBLE is set but Temporal Byte Decoder is used"
#endif

#ifdef RANDOM_ACCESS
    #error "RangeANS encoding does not support RANDOM_ACCESS"
#endif

#ifdef DECODE_FROM_SHARED_MEMORY
    #error "RangeANS encoding does not support DECODE_FROM_SHARED_MEMORY"
#endif

#if CACHE_MODE != CACHE_BRICKS
    #error "RangeANS encoding only supports CACHE_MODE set to CACHE_BRICKS"
#endif

#if defined(SEPARATE_DETAIL) && ENCODING_MODE != DOUBLE_TABLE_RANS_ENC
    #error "SEPARATE_DETAIL only supported in double table RangeANS encoding"
#endif

// SERIAL ENCODING -----------------------------------------------------------------------------------------------------

struct CSGVReadState {
    uint idxE;              ///< read position in brick encoding (counted in nibbles without rANS, in bytes with rANS)
    uint rans_state;        ///< rANS decoder state
    uint rans_tab_offset;   ///< rANS frequency table lookup offset: 0u in base levels, 17u in second detail level table
};

// TEMPORAL BIT DEBUG --------------------------------------------------------------------------------------------------
void checkTemporalBit(const uint brick_idx, const uint decoded_brick_start_uint, const uint output_size, const uvec3 valid_brick_size,
const bool before, const uint start_at_inv_lod, const uint target_inv_lod, const uint time_step, const uint previous_time_step) {
    // Iterate over output elements in the brick's cache region in encoding order (Z-curve) within the current LoD
    uint lod_width = (1u << target_inv_lod) / (1u << start_at_inv_lod);
    uint index_step = (lod_width * lod_width * lod_width);

    uint lod_start = uint((1 << (3 * (target_inv_lod))) * 8.f / 7.f); // -1. Subtract 1 later in the loop for consistency reasons;
    uint parent_lod_start;
    for (uint inv_lod = start_at_inv_lod; inv_lod <= target_inv_lod; inv_lod++) {
        parent_lod_start = lod_start;
        uint lod_dim = uint(output_size / lod_width);
        lod_start -= lod_dim * lod_dim * lod_dim;
        for (uint i = 0u; i < output_size * output_size * output_size; i += index_step) {
            uint current_idx = lod_start + _cache_pos2idx(enumBrickPos(i) / lod_width);

            if (before) {
                // check all entries for lsb of previous time_step
                if (readEntryWithTemporalBitFromCache(decoded_brick_start_uint, current_idx) != INVALID && !compareTimeStepWithEntryFromCache(decoded_brick_start_uint, current_idx, previous_time_step, true)) {
                    debugPrintfEXT("Before COMPARE: Temporal Bit for brick %u, %u is %u but %u is expected in prev time step %u and current time step %u for label %u", brick_idx, current_idx, getTemporalBit(decoded_brick_start_uint, current_idx), previous_time_step & 1u, previous_time_step, time_step, readEntryFromCache(decoded_brick_start_uint, current_idx));
                    return;
                }
            } else {
                // check all entries for lsb of current time_step
                if (readEntryWithTemporalBitFromCache(decoded_brick_start_uint, current_idx) == INVALID) {
                    debugPrintfEXT("After INVALID: Temporal Bit for brick %u, %u is %u but %u is expected in prev time step %u and current time step %u for label %u", brick_idx, current_idx, getTemporalBit(decoded_brick_start_uint, current_idx), time_step & 1u, previous_time_step, time_step, readEntryFromCache(decoded_brick_start_uint, current_idx));
                    return;
                } else if (!compareTimeStepWithEntryFromCache(decoded_brick_start_uint, current_idx, time_step, true)) {
                    debugPrintfEXT("After COMPARE: Temporal Bit for brick %u, %u is %u but %u is expected in prev time step %u and current time step %u for label %u,  & (1u << 31) %u, >> 31 %u", brick_idx, current_idx, getTemporalBit(decoded_brick_start_uint, current_idx), time_step & 1u, previous_time_step, time_step, readEntryFromCache(decoded_brick_start_uint, current_idx), readEntryFromCache(decoded_brick_start_uint, current_idx) & (1u << 31), (readEntryFromCache(decoded_brick_start_uint, current_idx) & (1u << 31)) >> 31);
                    return;
                }
            }
//            debugPrintfEXT("No matching case for temporal bit: Temporal Bit for brick %u, %u is %u but %u is expected in prev time step %u and current time step %u for label %u", brick_idx, current_idx, getTemporalBit(decoded_brick_start_uint, current_idx), time_step & 1u, previous_time_step, time_step, readEntryFromCache(decoded_brick_start_uint, current_idx));

        }
        index_step /= 8u;
        lod_width /= 2u;
    }
}


uint _readNextLodOperationFromEncoding(EncodingRef brick_start, inout CSGVReadState state) {
    return rans_itr_nextSymbol(state.rans_state, brick_start, state.idxE, state.rans_tab_offset);
}


/** Decompresses the brick from the encoding array to the cache region at decoded_brick_start_uint up to the given
 * inverse LoD.
 * If start_at_inv_lod == 0, it is assumed that the output brick cache is set to INVALID at all entries.
 * If start_at_inv_lod > 0, it is assumed that the output brick cache is fully decoded up to (start_at_inv_lod-1).
 * Start_at_inv_Lod must not be the finest possible LoD. */
void decompressCSGVBrick(const uint brick_idx,
                         const uvec3 valid_brick_size, const uint start_at_inv_lod, const uint target_inv_lod,
                         const uint decoded_brick_start_uint, const uint time_step, const uint previous_time_step) {

//    fillCSGVBrickOperations(decoded_brick_start_uint, target_inv_lod, INVALID, 0u);
    if (brick_idx == 58)
        debugPrintfEXT("Decompress Brick AT TIME STEP %u with Prev Time Step %u \n", time_step, previous_time_step);
    // safe test: do not decompress anything, instead fill the voxels with dummy values.
//     fillCSGVBrick(decoded_brick_start_uint, target_inv_lod, (brick_idx / 7) % getBrickPaletteLengthTemporal(brick_idx, frame));
//     return;

    if (resetCacheThisTimeStep(time_step, previous_time_step)) {
        // the cache region must be prepared with resetCSGVBrick before decoding
        #ifdef PALETTE_CACHE
            assertf(readEntryFromCache(decoded_brick_start_uint, 0u) == 0, "brick cache region at %u not reset before decoding", CSGV_DECODING_ARRAY[decoded_brick_start_uint]);
        #else
            assertf(readEntryWithTemporalBitFromCache(decoded_brick_start_uint, 0u) == INVALID, "brick cache region at %u not reset before decoding", CSGV_DECODING_ARRAY[decoded_brick_start_uint]);
            assertf(readEntryWithTemporalBitFromOperationsCache(decoded_brick_start_uint, 0u) == INVALID, "operations cache brick cache region at %u not reset before decoding", CSGV_DECODING_ARRAY[decoded_brick_start_uint]);
        #endif
    }
    // The starting position of the current LoD in the encoding array, measured in elements of entry_t. Taken from first brick header entries.
    uint local_lod_i;           // [0, 7] local index of element within the LoD block of the coarser parent element.
                                // Used for parent_value and neighbor-lookup index.

    // Obtain a reference to the uint buffer containing this bricks encoding.
    EncodingRef brick_encoding = getBrickEncodingRefTemporal(brick_idx, time_step);
    const uint brick_encoding_length = getBrickEncodingLengthTemporal(brick_idx, time_step);
#ifndef PALETTE_CACHE
    EncodingRef brick_palette = brick_encoding;
#endif

    // the palette starts at the end of the encoding block
#ifdef PALETTE_CACHE
    uint paletteE = 1u;         // 0 is the magic number for unwritten output elements. 1 the first palette entry
#else
    uint paletteE = brick_encoding_length - 1u;
#endif
    CSGVReadState readState;    // read and changed in the _readNextLodOperationFromEncoding function

    readState.idxE = brick_encoding.buf[start_at_inv_lod];  // current read entry, in number of bytes (8 bit)
#ifdef TEMPORAL_COMPRESSION_BYTE_TEMPORAL_RANS
    if (isKeyFrame(time_step))
        readState.rans_tab_offset = 0u;
    else
        readState.rans_tab_offset = (RANS_ALPHABET_SIZE_BYTE + 1) * 2;
#else
    readState.rans_tab_offset = 0u;
#endif
    rans_itr_initDecoding(readState.rans_state, brick_encoding, readState.idxE);

    uint output_size = (1u << target_inv_lod); // voxel count in each output brick dim. for LoD. BRICK_SIZE on finest LoD.
    uint lod_width = (1u << target_inv_lod) / (1u << start_at_inv_lod);
    uint index_step = (lod_width * lod_width * lod_width);
    uint parent_value;

    uint lod_start = uint((1 << (3 * (target_inv_lod))) * 8.f / 7.f); // -1. Subtract 1 later in the loop for consistency reasons;
    uint parent_lod_start;

    assertf(target_inv_lod < LOD_COUNT, "target_inv_lod %v3u ", uvec3(target_inv_lod, start_at_inv_lod, lod_width));

    if (!isKeyFrame(time_step))
        checkTemporalBit(brick_idx, decoded_brick_start_uint, output_size, valid_brick_size, true, start_at_inv_lod, target_inv_lod, time_step, previous_time_step);

    // Brick encoding order goes from the coarsest inverse LoD (0) to the finest invese LoD (LOD_COUNT - 1).
    for (uint inv_lod = start_at_inv_lod; inv_lod <= target_inv_lod; inv_lod++) {
        parent_lod_start = lod_start;
        uint lod_dim = uint(output_size / lod_width);
        lod_start -= lod_dim * lod_dim * lod_dim;

        if (inv_lod == LOD_COUNT - 1u) {
            #ifdef TEMPORAL_COMPRESSION_BYTE_TEMPORAL_RANS
                if (isKeyFrame(time_step)) {
                    // Use the detail freq. table (which is offset by RANS_ALPHABET_SIZE_BYTE + 1) from now on.
                    readState.rans_tab_offset = RANS_ALPHABET_SIZE_BYTE + 1;
                    readState.idxE = brick_encoding.buf[inv_lod];
                    rans_itr_initDecoding(readState.rans_state, brick_encoding, readState.idxE);
                } else {
                    // Use the temporal detail freq. table (which is offset by (RANS_ALPHABET_SIZE_BYTE + 1) * 3) from now on.
                    readState.rans_tab_offset = (RANS_ALPHABET_SIZE_BYTE + 1) * 3;
                    readState.idxE = brick_encoding.buf[inv_lod];
                    rans_itr_initDecoding(readState.rans_state, brick_encoding, readState.idxE);
                }
            #else
                // Use the detail freq. table (which is offset by RANS_ALPHABET_SIZE_BYTE + 1) from now on.
                readState.rans_tab_offset = RANS_ALPHABET_SIZE_BYTE + 1;
                #ifdef SEPARATE_DETAIL
                    brick_encoding = getBrickDetailEncodingRefTemporal(brick_idx, time_step);
                    readState.idxE = 0u;
                #else
                    // Detail level rANS encoding starts at a new uint
                    readState.idxE = brick_encoding.buf[inv_lod];
                #endif
                rans_itr_initDecoding(readState.rans_state, brick_encoding, readState.idxE);
            #endif
        }

        // Iterate over output elements in the brick's cache region in encoding order (Z-curve) within the current LoD
        for (uint i = 0u; i < output_size * output_size * output_size; i += index_step) {
            uint current_idx = lod_start + _cache_pos2idx(enumBrickPos(i) / lod_width);

            // Entries in the current LoD span 2*2*2=8 elements of the coarser LoD above.
            // Every 8th element the new parent is fetched.
            // every 8th element (we span 2*2*2=8 elements of the coarse LOD above), we fetch the new parent
            local_lod_i = (i % (index_step*8))/index_step;
            if (inv_lod > 0u && i % (index_step*8) == 0) {
                // If the last element of this 2x2x2 block is set, the subtree is already filled completely.
                // This indicates that a STOP_BIT_BYTE was set for this area and it can be skipped.
                // if stop bit is set from last time step, ignore it and continue decompression
                if (readEntryWithTemporalBitFromCache(decoded_brick_start_uint, lod_start + _cache_pos2idx(enumBrickPos(i + (index_step * 7)) / lod_width)) != INVALID
                && compareTimeStepWithEntryFromCache(decoded_brick_start_uint, lod_start + _cache_pos2idx(enumBrickPos(i + (index_step * 7)) / lod_width), time_step)) {
                    i += (index_step*7);
                    continue;
                }
                uint parent_index = parent_lod_start + _cache_pos2idx(enumBrickPos(i) / (lod_width * 2));
                parent_value = readEntryWithTemporalBitFromCache(decoded_brick_start_uint, parent_index);
            }

            // Get the next operation from the brick encoding stream and apply it.
            uint operation = _readNextLodOperationFromEncoding(brick_encoding, readState);

            // Extract least significant 3 bits that store the operation.
            uint operation_lsb = operation & ~(STOP_BIT_BYTE | TEMPORAL_STOP_BIT_BYTE | TEMPORAL_DELTA_BITS);
            if (operation_lsb == PARENT) {
                assert((parent_value & ~(1u << 31)) != INVALID, "Entry is INVALID Parent");
                writeEntryToCache(decoded_brick_start_uint, current_idx, parent_value, time_step);
                writeEntryToOperationsCache(decoded_brick_start_uint, current_idx, OP_PARENT_BIT, time_step);
            }
            else if (operation_lsb <= NEIGHBOR_Z) {
                assert((_valueOfNeighborCache(_cache_idx2pos(i), local_lod_i, lod_width, int(operation_lsb - NEIGHBOR_X), decoded_brick_start_uint, lod_start, parent_lod_start) & ~(1u << 31)) != INVALID, "Entry is INVALID Neighbor");
                // Handle NEIGHBOR_X (1), NEIGHBOR_Y (2), and NEIGHBOR_Z (3) with another offset lookup.
                writeEntryToCache(decoded_brick_start_uint, current_idx, _valueOfNeighborCache(_cache_idx2pos(i), local_lod_i, lod_width, int(operation_lsb - NEIGHBOR_X), decoded_brick_start_uint, lod_start, parent_lod_start), time_step);
                const uint map_to_operation_bit[] = {OP_NEIGHBORX_BIT, OP_NEIGHBORY_BIT, OP_NEIGHBORZ_BIT};
                writeEntryToOperationsCache(decoded_brick_start_uint, current_idx, map_to_operation_bit[operation_lsb - NEIGHBOR_X], time_step);
            }
            else if (operation_lsb == PALETTE_ADV) {
                assert((brick_palette.buf[paletteE-1] & ~(1u << 31)) != INVALID, "Entry is Palette ADV");
                writeEntryToCache(decoded_brick_start_uint, current_idx, brick_palette.buf[paletteE--], time_step);
                writeEntryToOperationsCache(decoded_brick_start_uint, current_idx, OP_DEBUG_PALETTE_ADV_BIT, time_step);
            }
            else if (operation_lsb == PALETTE_LAST) {
                assert((brick_palette.buf[paletteE+1] & ~(1u << 31)) != INVALID, "Entry is INVALID Palette Last");
                writeEntryToCache(decoded_brick_start_uint, current_idx, brick_palette.buf[paletteE+1], time_step);
                writeEntryToOperationsCache(decoded_brick_start_uint, current_idx, OP_PALETTE_LAST_BIT, time_step);
            }
            else if (operation_lsb == TEMPORAL_LAST) {
                // currently only used for finstest LOD level -> prev_time_step already decoded to finest LOD level
                uint label_from_cache = readEntryWithTemporalBitFromCache(decoded_brick_start_uint, current_idx);
                uint label_with_time_bit_from_cache = readEntryFromCache(decoded_brick_start_uint, current_idx);
//                assert(label_from_cache != INVALID, "Temporal Last reads INVALID label");

                if (!compareTimeStepWithEntryFromCache(decoded_brick_start_uint, current_idx, previous_time_step)) {
                    uint temp_i = i % (index_step * 8);
                    if (inv_lod > 0u) {
                        debugPrintfEXT("Wrong Time Bit in Cache for label %u with time bit %u in time step %u with prev time step %u, last_child label %u, operation_lsb %u", label_with_time_bit_from_cache, getTemporalBit(decoded_brick_start_uint, i), time_step, previous_time_step, readEntryFromCache(decoded_brick_start_uint, temp_i + (index_step * 7)), operation_lsb);
                    }
                }

                if (label_from_cache == INVALID)
                    debugPrintfEXT("INVALID Label in Cache for label %u with time bit %u in time step %u with prev time step %u", label_with_time_bit_from_cache, getTemporalBit(decoded_brick_start_uint, i), time_step, previous_time_step);
                writeEntryToCache(decoded_brick_start_uint, current_idx, label_from_cache, time_step);
                writeEntryToOperationsCache(decoded_brick_start_uint, current_idx, OP_TEMPORAL_LAST_BIT, time_step);
            }
            else if (operation_lsb >= TEMPORAL_NEIGHBOR_X && operation_lsb <= TEMPORAL_NEIGHBOR_Z) {
                assert((_valueOfNeighborCacheTemporal(_cache_idx2pos(i), local_lod_i, lod_width, int(operation_lsb - TEMPORAL_NEIGHBOR_X), decoded_brick_start_uint, lod_start) & ~(1u << 31)) != INVALID, "Entry is INVALID Neighbor");
                // Handle NEIGHBOR_X (1), NEIGHBOR_Y (2), and NEIGHBOR_Z (3) with another offset lookup.
                writeEntryToCache(decoded_brick_start_uint, current_idx, _valueOfNeighborCacheTemporal(_cache_idx2pos(i), local_lod_i, lod_width, int(operation_lsb - TEMPORAL_NEIGHBOR_X), decoded_brick_start_uint, lod_start), time_step);
                const uint map_to_operation_bit[] = {OP_TEMPORAL_NEIGHBORX_BIT, OP_TEMPORAL_NEIGHBORY_BIT, OP_TEMPORAL_NEIGHBORZ_BIT};
                writeEntryToOperationsCache(decoded_brick_start_uint, current_idx, map_to_operation_bit[operation_lsb - TEMPORAL_NEIGHBOR_X], time_step);
            }
            else if (operation_lsb >= TEMPORAL_DELTA_X && operation_lsb <= TEMPORAL_DELTA_Z) {
                uint delta = bitfieldExtract(operation, 4, 2);
                writeEntryToCache(decoded_brick_start_uint, current_idx, _valueOfNeighborCacheTemporal(_cache_idx2pos(i), local_lod_i, lod_width, int(operation_lsb - TEMPORAL_DELTA_X), decoded_brick_start_uint, lod_start, delta + 2u), time_step);
                const uint map_to_operation_bit[] = {OP_TEMPORAL_DELTA_X_BIT, OP_TEMPORAL_DELTA_Y_BIT, OP_TEMPORAL_DELTA_Z_BIT};
                writeEntryToOperationsCache(decoded_brick_start_uint, current_idx, bitfieldInsert(map_to_operation_bit[operation_lsb - TEMPORAL_DELTA_X], delta, 30, 2), time_step);
            }
            else if (operation_lsb == PALETTE_D) {
                #if ((OP_MASK & OP_USE_OLD_PAL_D_BIT) != 0)
                    const uint palette_delta = _readNextLodOperationFromEncoding(brick_encoding, readState);
                    writeEntryToOperationsCache(decoded_brick_start_uint, current_idx, OP_USE_OLD_PAL_D_BIT, time_step);
                #else
                    uint palette_delta = 0u;
                    while (true) {
                        uint next_delta_bits = _readNextLodOperationFromEncoding(brick_encoding, readState);
                        // 3 LSB are the next three bits of delta
                        palette_delta = (palette_delta << 3u) | (next_delta_bits & 7u);
                        if ((next_delta_bits & 8u) == 0u)
                            break;
                    }
                    writeEntryToOperationsCache(decoded_brick_start_uint, current_idx, OP_PALETTE_D_BIT, time_step);
                #endif
                assert((brick_palette.buf[paletteE + palette_delta + 2u] & ~(1u << 31)) != INVALID, "Entry is INVALID Palette D");
                writeEntryToCache(decoded_brick_start_uint, current_idx, brick_palette.buf[paletteE + palette_delta + 2u], time_step);
            }

            // The region is constant if the stop bit is set. All following child voxels are set to the current value.
            if ((operation & STOP_BIT_BYTE) > 0u) {
                copyBrickTemporal(decoded_brick_start_uint, lod_start, inv_lod, target_inv_lod, lod_width, index_step, i, time_step, false, readEntryWithTemporalBitFromCache(decoded_brick_start_uint, current_idx), output_size);
            } else if ((operation & TEMPORAL_STOP_BIT_BYTE) > 0u) {
                copyBrickTemporal(decoded_brick_start_uint, lod_start, inv_lod, target_inv_lod, lod_width, index_step, i, time_step, true, INVALID, output_size);
            }

//            if (i == 0 && time_step == 3 && brick_idx == 6)
//                debugPrintfEXT("Brick idx %u, lod %u, op lsb %u label %u", brick_idx, inv_lod, operation_lsb, readEntryFromCache(decoded_brick_start_uint, current_idx));

//            if ((operation & STOP_BIT_BYTE) > 0u) {
//                    uint current_output_voxel_value = readEntryWithTemporalBitFromCache(decoded_brick_start_uint, i); // No need because writeEntryToCache sets the time step bit
//                    for (uint n = i; n < i + index_step; n++) {
//                        writeEntryToCache(decoded_brick_start_uint, n, current_output_voxel_value, time_step);
//                        }
//            } else if ((operation & TEMPORAL_STOP_BIT_BYTE) > 0u) {
//                for (uint n = i + 1; n < i + index_step; n++) {
//                    uint current_output_voxel_value = readEntryWithTemporalBitFromCache(decoded_brick_start_uint, n);
//                    writeEntryToCache(decoded_brick_start_uint, n, current_output_voxel_value, time_step);
//                }
//            }
        }
        // The next LoD block uses half the block width and an eigths of the index_step respectively.
        index_step /= 8u;
        lod_width /= 2u;
    }
    if (!isKeyFrame(time_step))
        checkTemporalBit(brick_idx, decoded_brick_start_uint, output_size, valid_brick_size, false, start_at_inv_lod, target_inv_lod, time_step, previous_time_step);
}

// RANDOM ACCESS DECODING ----------------------------------------------------------------------------------------------

// DEBUGGING AND STATISTICS --------------------------------------------------------------------------------------------


bool verifyBrickCompression(const uint brick_idx, const uint time_step, const uint previous_time_step) {

    // Obtain a reference to the uint buffer containing this bricks encoding.
    EncodingRef brick_encoding = getBrickEncodingRefTemporal(brick_idx, time_step);
    const uint brick_encoding_length = getBrickEncodingLengthTemporal(brick_idx, time_step);
    const uint header_start_lods = LOD_COUNT;

    // check brick having an encoding length greater than header size + 1 operation + 1 palette entry
    if (brick_encoding_length < HEADER_SIZE + 1u + 1u) {
        debugPrintfEXT("brick encoding is shorter than minimum. (header size + 1 encoding + 1 palette) = %u but is %u", HEADER_SIZE + 2u, brick_encoding_length);
        return false;
    }

    // check first header entry being HEADER_SIZE * 4
    if(brick_encoding.buf[0] != HEADER_SIZE * 4u) {
        debugPrintfEXT("first encoding starts 8bit must be header*4");
        return false;
    }

    // check encoding starts being in ascending order
    // note: the header count the number of entries, except the last entry when using double table rANS
    // for which this entry refers to the raw 4 bit index at which the detail encoding starts AFTER packing the earlier LoDs
    for (uint l = 1; l < header_start_lods; l++) {
        uint distance = brick_encoding.buf[l] - brick_encoding.buf[l - 1];
        if(distance < 0u) {
            debugPrintfEXT("encoding starts are not in ascending order");
            return false;
        }
    }

    // Brick headers do no longer store palette offsets
    // check palette start of first LoD being 0 and second LoD being 1
//    if (brick_encoding.buf[header_start_lods] != 0u) {
//        debugPrintfEXT("first palette start must be 0");
//        return false;
//    }
//    if (brick_encoding.buf[header_start_lods + 1u] != 1u) {
//        debugPrintfEXT("second palette start must be 1");
//        return false;
//    }
//
//    // check palette starts being in ascending order
//    for(int l = 2u; l <= LOD_COUNT + 1; l++) {
//        if(brick_encoding[header_start_lods + l] < brick_encoding[header_start_lods + l - 1]) {
//            error << "  palette starts are not in ascending order\n";
//            break;
//        }
//    }

    uint palette_size = brick_encoding.buf[PALETTE_SIZE_HEADER_INDEX];
    // check palette size not being zero
    if (palette_size == 0u) {
        debugPrintfEXT("palette size is zero");
        return false;
    }

    //    // check palette size + encoding start of last LoD being shorter than the brick encoding
    //    if (palette_size + brick_encoding[header_start_lods]/8u > brick_encoding_length) {
    //        error << "  palette size and encoding of first (L-1) levels are longer than the total brick encoding\n";
    //    }

    return true;
}

#endif // RANGE_ANS_DECODER_GLSL
