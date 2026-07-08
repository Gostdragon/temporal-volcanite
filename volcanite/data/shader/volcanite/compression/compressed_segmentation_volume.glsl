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

#ifndef COMPRESSED_SEGMENTATION_VOLUME_GLSL
#define COMPRESSED_SEGMENTATION_VOLUME_GLSL

#ifndef CSGV_DECODING_ARRAY
 #define CSGV_DECODING_ARRAY g_decoding
#endif

#ifndef CSGV_OPERATIONS_ARRAY
 #define CSGV_OPERATIONS_ARRAY g_operations_cache
#endif

#include "cpp_glsl_include/csgv_constants.incl"

#include "volcanite/compression/csgv_utils.glsl"
#include "morton.glsl"

// some compile time invariants
#if defined(RANDOM_ACCESS) && defined(PALETTE_CACHE)
    #error "random access cannot be used with palette cache"
#endif

#if !defined(RANDOM_ACCESS) && defined(DECODE_FROM_SHARED_MEMORY)
    #error "DECODE_FROM_SHARED_MEMORY can only be used with RANDOM_ACCESS"
#endif


// Read Decoded Bricks (Cache Read) ------------------------------------------------------------------------------------

uint _cache_pos2idx(const uvec3 voxel_pos_in_brick) {
    return morton3Dp2i(voxel_pos_in_brick);
}

uvec3 enumBrickPos(uint i) {
    return morton3Di2p(i);
}

#if CACHE_MODE == CACHE_BRICKS

/** Returns the label at the cache_idx_in_brick-th entry from the brick's cache region. The region starts at
 * decoded_brick_start_uint in the cache array. If a palletized cache is used, the palette index of the label is
 * returned instead. */
uint readEntryFromCache(uint decoded_brick_start_uint, uint cache_idx_in_brick) {
#ifdef PALETTE_CACHE
    uint cache_uint_to_read = decoded_brick_start_uint                            // start uint
                              + cache_idx_in_brick / g_cache_indices_per_uint;    // uint within the cache region
    // Return a palette index in [1, brickPaletteLength]
    return bitfieldExtract(CSGV_DECODING_ARRAY[cache_uint_to_read],
                            int((cache_idx_in_brick % g_cache_indices_per_uint) * g_cache_palette_idx_bits),
                            int(g_cache_palette_idx_bits));
#else
    return CSGV_DECODING_ARRAY[decoded_brick_start_uint + cache_idx_in_brick];
#endif // ifdef PALETTE_CACHE
}
uint readEntryFromOperationsCache(uint decoded_brick_start_uint, uint cache_idx_in_brick) {
#ifdef PALETTE_CACHE
    uint cache_uint_to_read = decoded_brick_start_uint                            // start uint
                              + cache_idx_in_brick / g_cache_indices_per_uint;    // uint within the cache region
    // Return a palette index in [1, brickPaletteLength]
    return bitfieldExtract(CSGV_OPERATIONS_ARRAY[cache_uint_to_read],
                            int((cache_idx_in_brick % g_cache_indices_per_uint) * g_cache_palette_idx_bits),
                            int(g_cache_palette_idx_bits));
#else
    return CSGV_OPERATIONS_ARRAY[decoded_brick_start_uint + cache_idx_in_brick];
#endif // ifdef PALETTE_CACHE
}
//CSGV_OPERATIONS_ARRAY[decoded_brick_start_uint + i] = val;//bitfieldInsert(val & ~(1u << 31), int(0u & 1u), 31, 1);
uint readEntryWithTemporalBitFromOperationsCache(uint decoded_brick_start_uint, uint cache_idx_in_brick) {
    #ifdef PALETTE_CACHE
    uint cache_uint_to_read = decoded_brick_start_uint                            // start uint
                              + cache_idx_in_brick / g_cache_indices_per_uint;    // uint within the cache region
    // Return a palette index in [1, brickPaletteLength]
    return bitfieldExtract(CSGV_OPERATIONS_ARRAY[cache_uint_to_read],
                           int((cache_idx_in_brick % g_cache_indices_per_uint) * g_cache_palette_idx_bits),
                           int(g_cache_palette_idx_bits));
    #else
        return CSGV_OPERATIONS_ARRAY[decoded_brick_start_uint + cache_idx_in_brick] & ~(1u << 31);
    #endif // ifdef PALETTE_CACHE
}

uint readEntryWithTemporalBitFromCache(uint decoded_brick_start_uint, uint cache_idx_in_brick) {
    return CSGV_DECODING_ARRAY[decoded_brick_start_uint + cache_idx_in_brick] & ~(1u << 31);
}

bool compareTimeStepWithEntryFromCache(uint decoded_brick_start_uint, uint cache_idx_in_brick, uint time_step) {
    uint cache_temporal_bit = (CSGV_DECODING_ARRAY[decoded_brick_start_uint + cache_idx_in_brick] & (1u << 31)) >> 31;
    uint time_step_bit = time_step & 1u;
    return cache_temporal_bit == time_step_bit;
//    return bitfieldExtract(CSGV_DECODING_ARRAY[decoded_brick_start_uint + cache_idx_in_brick], 31, 1) == (time_step & 1u);
}

bool compareTimeStepWithEntryFromCache(uint decoded_brick_start_uint, uint cache_idx_in_brick, uint time_step, bool check_temporal_bit) {
    if (!check_temporal_bit) return false;

    uint cache_temporal_bit = (CSGV_DECODING_ARRAY[decoded_brick_start_uint + cache_idx_in_brick] & (1u << 31)) >> 31;
    uint time_step_bit = time_step & 1u;

    uint cache_temporal_bit_new = (CSGV_DECODING_ARRAY[decoded_brick_start_uint + cache_idx_in_brick] >> 31) & 1u;

    uint cache_value = CSGV_DECODING_ARRAY[decoded_brick_start_uint + cache_idx_in_brick];
    uint masked = cache_value & (1u << 31);
    uint shifted = masked >> 31;
    uint time_bit = time_step & 1u;
    uint label_wo_time_bit = cache_value & ~(1u << 31);

    if (cache_temporal_bit != time_step_bit && label_wo_time_bit != INVALID) {
        debugPrintfEXT("cache_value: %u, masked: %u, shifted: %u, time_bit: %u \n", cache_value, masked, shifted, time_bit);
    }

    return cache_temporal_bit == time_step_bit;


    //    return bitfieldExtract(CSGV_DECODING_ARRAY[decoded_brick_start_uint + cache_idx_in_brick], 31, 1) == (time_step & 1u);
}

bool testCompare(uint entry, uint time_step) {
    return ((entry & (1u << 31)) >> 31) == (time_step & 1u);
}

uint getTemporalBit(uint decoded_brick_start_uint, uint cache_idx_in_brick) {
    return (CSGV_DECODING_ARRAY[decoded_brick_start_uint + cache_idx_in_brick] & (1u << 31)) >> 31;
}

uint getTemporalBitOperations(uint decoded_brick_start_uint, uint cache_idx_in_brick) {
    return (CSGV_OPERATIONS_ARRAY[decoded_brick_start_uint + cache_idx_in_brick] & (1u << 31)) >> 31;
}

#ifndef CSGV_READ_ONLY
/** Writes the label entry to the cache cache_idx_in_brick element in the brick region at decoded_brick_start_uint.
 * If a palletized cache is used, writes the least significant g_cache_palette_idx_bits bits from entry instead. */
void writeEntryToCache(uint decoded_brick_start_uint, uint cache_idx_in_brick, uint entry) {
#ifdef PALETTE_CACHE
    uint cache_uint_to_write = decoded_brick_start_uint                            // start uint
                               + cache_idx_in_brick / g_cache_indices_per_uint;    // uint within the cache region
    CSGV_DECODING_ARRAY[cache_uint_to_write] =
                            bitfieldInsert(CSGV_DECODING_ARRAY[cache_uint_to_write],
                                            entry,
                                            int((cache_idx_in_brick % g_cache_indices_per_uint) * g_cache_palette_idx_bits),
                                            int(g_cache_palette_idx_bits));
#else
    #if defined(TEMPORAL_COMPRESSION_BYTE) || defined(TEMPORAL_COMPRESSION_NIBBLE)
        CSGV_DECODING_ARRAY[decoded_brick_start_uint + cache_idx_in_brick] = bitfieldInsert(entry & ~(1u << 31), int(g_time_step & 1u), 31, 1);
    #else
        CSGV_DECODING_ARRAY[decoded_brick_start_uint + cache_idx_in_brick] = entry;
    #endif // ifdef TEMPORAL_COMPRESSION_BYTE || TEMPORAL_COMPRESSION_NIBBLE
#endif // ifdef PALETTE_CACHE
}

void writeEntryToCache(uint decoded_brick_start_uint, uint cache_idx_in_brick, uint entry, uint time_step) {
#ifdef PALETTE_CACHE
    uint cache_uint_to_write = decoded_brick_start_uint                            // start uint
    + cache_idx_in_brick / g_cache_indices_per_uint;    // uint within the cache region
    CSGV_DECODING_ARRAY[cache_uint_to_write] =
    bitfieldInsert(CSGV_DECODING_ARRAY[cache_uint_to_write],
                   entry,
                   int((cache_idx_in_brick % g_cache_indices_per_uint) * g_cache_palette_idx_bits),
                   int(g_cache_palette_idx_bits));
#else
    #if defined(TEMPORAL_COMPRESSION_BYTE) || defined(TEMPORAL_COMPRESSION_NIBBLE)
        CSGV_DECODING_ARRAY[decoded_brick_start_uint + cache_idx_in_brick] = bitfieldInsert(entry & ~(1u << 31), int(time_step & 1u), 31, 1);
    #else
        CSGV_DECODING_ARRAY[decoded_brick_start_uint + cache_idx_in_brick] = entry;
    #endif // ifdef TEMPORAL_COMPRESSION_BYTE || TEMPORAL_COMPRESSION_NIBBLE
#endif // ifdef PALETTE_CACHE
}

#if defined(TEMPORAL_COMPRESSION_NIBBLE) || defined(TEMPORAL_COMPRESSION_BYTE)
void writeEntryToOperationsCache(uint decoded_brick_start_uint, uint cache_idx_in_brick, uint entry, uint time_step) {
#else
void writeEntryToOperationsCache(uint decoded_brick_start_uint, uint cache_idx_in_brick, uint entry) {
#endif
#ifdef PALETTE_CACHE
    uint cache_uint_to_write = decoded_brick_start_uint                            // start uint
        + cache_idx_in_brick / g_cache_indices_per_uint;    // uint within the cache region
    CSGV_OPERATIONS_ARRAY[cache_uint_to_write] =
    bitfieldInsert(CSGV_OPERATIONS_ARRAY[cache_uint_to_write],
                   entry,
                   int((cache_idx_in_brick % g_cache_indices_per_uint) * g_cache_palette_idx_bits),
                   int(g_cache_palette_idx_bits));
#else
    #if defined(TEMPORAL_COMPRESSION_BYTE) || defined(TEMPORAL_COMPRESSION_NIBBLE)
        CSGV_OPERATIONS_ARRAY[decoded_brick_start_uint + cache_idx_in_brick] = bitfieldInsert(entry & ~(1u << 31), int(time_step & 1u), 31, 1);
    #else
        CSGV_OPERATIONS_ARRAY[decoded_brick_start_uint + cache_idx_in_brick] = entry;
    #endif // ifdef TEMPORAL_COMPRESSION_BYTE || TEMPORAL_COMPRESSION_NIBBLE
#endif // ifdef PALETTE_CACHE
}
#endif // ifdef CSGV_READ_ONLY

#ifdef PALETTE_CACHE
/** Returns the label for the voxel position within the brick starting at the given base element.
 * @param decoded_inv_lod the state of the brick in CSGV_DECODING_ARRAY *must* be a full decoding up to this inv_lod
 * @param brick_voxel the coordinate of the lookup voxel on the *finest* lod, even if the lookup is for a coarser lod */
uint readCSGVPaletteBrick(const uvec3 brick_voxel, const uint decoded_inv_lod, const uint decoded_brick_start_uint, const uint brick_idx) {
    // TODO: why pass decoded_inv_lod and decoded_brick_start_uint? pass the brick_idx and read cache info here
    // Determine which index element to read from the cache region.
    uint lod_width = BRICK_SIZE >> decoded_inv_lod;
    assertf(!any(greaterThan(brick_voxel, uvec3(20000))), "readCSGVPaletteBrick %v3u", brick_voxel);
    uint cache_idx_in_brick = _cache_pos2idx(brick_voxel) / (lod_width * lod_width * lod_width);

    // By design, the first palette index is 1, meaning it can be substract directly from the brick's encoding length.
    uint palette_idx = readEntryFromCache(decoded_brick_start_uint, cache_idx_in_brick);
    assertf(palette_idx > 0 && palette_idx <= getBrickPaletteLength(brick_idx),
            "read palette index is 0 or greater than palette size from cache (idx, palette size) = %v2u",
            uvec2(palette_idx, getBrickPaletteLength(brick_idx)));
    return getBrickEncodingRef(brick_idx).buf[getBrickEncodingLength(brick_idx) - palette_idx];
}
#else
/** Returns the label for the voxel position within the brick starting at the given base element.
 * @param decoded_inv_lod the state of the brick in CSGV_DECODING_ARRAY *must* be a full decoding up to this inv_lod
 * @param brick_voxel the coordinate of the lookup voxel on the *finest* lod, even if the lookup is for a coarser lod */
uint readCSGVBrick(const uvec3 brick_voxel, const uint decoded_inv_lod, const uint decoded_brick_start_uint) {
    // TODO: why pass decoded_inv_lod and decoded_brick_start_uint? pass the brick_idx and read cache info here
    uint lod_width = BRICK_SIZE >> decoded_inv_lod;

    #if defined(TEMPORAL_COMPRESSION_BYTE) || defined(TEMPORAL_COMPRESSION_NIBBLE)
        // no shift for lod_start needed, since the brick is only decoded to decoded_inv_lod (lod_start is always zero)
        uint operations_bits = readEntryWithTemporalBitFromOperationsCache(decoded_brick_start_uint, (_cache_pos2idx(brick_voxel) / (lod_width * lod_width * lod_width)));
        uint operations_bits_lsb = operations_bits & ~(OP_STOP_BIT | OP_TEMPORAL_STOP_BIT | OP_TEMPORAL_DELTA_DISTANCE_BITS);
        uint delta = bitfieldExtract(operations_bits, 30, 2);

        if (operations_bits == INVALID)
            debugPrintfEXT("INVALID in operations array operations_bit %u time step %u brick voxel %v3u", operations_bits, g_time_step, brick_voxel);
        else if (getTemporalBitOperations(decoded_brick_start_uint, (_cache_pos2idx(brick_voxel) / (lod_width * lod_width * lod_width))) == INVALID)
            debugPrintfEXT("Wrong time step bit in operations array operations_bits %u time step %u brick voxel %v3u", operations_bits, g_time_step, brick_voxel);
        else if ((operations_bits & g_animation_operations_mask) > 0) {
            if ((operations_bits_lsb & OP_TEMPORAL_DELTA_BITS) > 0u) {
                if (delta == g_temporal_delta_distance)
                    return readEntryWithTemporalBitFromCache(decoded_brick_start_uint,
                                                         (_cache_pos2idx(brick_voxel) / (lod_width * lod_width * lod_width)));
            } else
                return readEntryWithTemporalBitFromCache(decoded_brick_start_uint,
                                                     (_cache_pos2idx(brick_voxel) / (lod_width * lod_width * lod_width)));
        }

        // return low label, which is almost always invisible
        return 0u;
    #else
     // no shift for lod_start needed, since the brick is only decoded to decoded_inv_lod (lod_start is always zero)
        uint operations_bits = readEntryFromOperationsCache(decoded_brick_start_uint, (_cache_pos2idx(brick_voxel) / (lod_width * lod_width * lod_width)));
        uint operations_bits_lsb = operations_bits & ~OP_STOP_BIT;

        if (operations_bits == INVALID)
            debugPrintfEXT("INVALID in operations array operations_bit %u time step %u brick voxel %v3u", operations_bits, g_time_step, brick_voxel);
        else if ((operations_bits & g_animation_operations_mask) > 0) {
            return readEntryFromCache(decoded_brick_start_uint,
                                      (_cache_pos2idx(brick_voxel) / (lod_width * lod_width * lod_width)));
        }

        // return low label, which is almost always invisible
        return 0u;

    #endif
}
#endif // ifdef PALETTE_CACHE

#endif // CACHE_MODE == CACHE_BRICKS
// Decoding (Cache Write) ----------------------------------------------------------------------------------------------
#ifndef CSGV_READ_ONLY

uvec3 _cache_idx2pos(uint i) {
    return morton3Di2p(i);
}


const ivec3 neighbor[8][3] = {  {ivec3(-1, 0, 0), ivec3(0, -1, 0), ivec3(0, 0, -1)},
                                {ivec3( 1, 0, 0), ivec3(0, -1, 0), ivec3(0, 0, -1)},
                                {ivec3(-1, 0, 0), ivec3(0,  1, 0), ivec3(0, 0, -1)},
                                {ivec3( 1, 0, 0), ivec3(0,  1, 0), ivec3(0, 0, -1)},
                                {ivec3(-1, 0, 0), ivec3(0, -1, 0), ivec3(0, 0,  1)},
                                {ivec3( 1, 0, 0), ivec3(0, -1, 0), ivec3(0, 0,  1)},
                                {ivec3(-1, 0, 0), ivec3(0,  1, 0), ivec3(0, 0,  1)},
                                {ivec3( 1, 0, 0), ivec3(0,  1, 0), ivec3(0, 0,  1)}};


#if CACHE_MODE == CACHE_BRICKS
#ifdef TEMPORAL_COMPRESSION_BYTE
uint _valueOfNeighborCache(const uvec3 brick_pos, const uint local_lod_i, const uint lod_width, const int neighbor_i, const uint decoded_brick_start_uint, const uint lod_start, const uint parent_lod_start) {
#else
uint _valueOfNeighborCache(const uvec3 brick_pos, const uint local_lod_i, const uint lod_width, const int neighbor_i, const uint decoded_brick_start_uint) {
#endif
    // Find the position of the neighbor and convert it to a memory index.
    ivec3 neighbor_pos = ivec3(brick_pos) + neighbor[local_lod_i][neighbor_i] * int(lod_width);
    assertf(all(greaterThanEqual(neighbor_pos, ivec3(0))) && all(lessThan(neighbor_pos, ivec3(BRICK_SIZE))), "neighbor voxel %v4i out of brick bounds", uvec4(neighbor_pos, lod_width));
    uint neighbor_index = _cache_pos2idx(uvec3(neighbor_pos));

    // In case the neighbor is not yet decoded on this level (this is the case if neighbor_index > pos_index <=> any
    // element of neighbor[local_lod_i][neighbor_i] is postive), the neighbor's parent's label has to be accessed
    // instead. The parent is at the lower multiple of (lod_width*8) position in the temporary decoding output.
    if (any(greaterThan(neighbor[local_lod_i][neighbor_i], ivec3(0)))) {
        neighbor_index -= neighbor_index % (lod_width * lod_width * lod_width * 8);
        #ifdef TEMPORAL_COMPRESSION_BYTE
            neighbor_index = _cache_pos2idx(enumBrickPos(neighbor_index) / (lod_width * 2u));//           neighbor_index / (lod_width * lod_width * lod_width * 8u);
            return readEntryWithTemporalBitFromCache(decoded_brick_start_uint, parent_lod_start + neighbor_index);
        #endif
    }

// Return index of neighbor or parent neighbor within the output brick.
#if defined(TEMPORAL_COMPRESSION_BYTE)
    neighbor_index = _cache_pos2idx(uvec3(neighbor_pos) / lod_width);
    return readEntryWithTemporalBitFromCache(decoded_brick_start_uint, lod_start + neighbor_index);
#elif defined(TEMPORAL_COMPRESSION_NIBBLE)
    return readEntryWithTemporalBitFromCache(decoded_brick_start_uint, neighbor_index);
#else
    return readEntryFromCache(decoded_brick_start_uint, neighbor_index);
#endif
}


#ifdef TEMPORAL_COMPRESSION_BYTE
uint _valueOfNeighborCacheTemporal(const uvec3 brick_pos, const uint local_lod_i, const uint lod_width, const int neighbor_i, const uint decoded_brick_start_uint, const uint lod_start) {
#else
uint _valueOfNeighborCacheTemporal(const uvec3 brick_pos, const uint local_lod_i, const uint lod_width, const int neighbor_i, const uint decoded_brick_start_uint) {
#endif
    // Find the position of the neighbor and convert it to a memory index.
    ivec3 neighbor_pos = ivec3(brick_pos) + neighbor[local_lod_i][neighbor_i] * int(lod_width);
    assertf(all(greaterThanEqual(neighbor_pos, ivec3(0))) && all(lessThan(neighbor_pos, ivec3(BRICK_SIZE))), "temporal neighbor voxel %v4i out of brick bounds", uvec4(neighbor_pos, lod_width));
    uint neighbor_index = _cache_pos2idx(uvec3(neighbor_pos));

    // In case the neighbor is not yet decoded on this level (this is the case if neighbor_index > pos_index <=> any
    // element of neighbor[local_lod_i][neighbor_i] is postive), the neighbor's parent's label has to be accessed
    // instead. The parent is at the lower multiple of (lod_width*8) position in the temporary decoding output.
    if(any(lessThan(neighbor[local_lod_i][neighbor_i], ivec3(0))))
        assert(false, "Access parent with temporal neighbors is forbitten, the previous parents do not exit anymore!");

// Return index of neighbor or parent neighbor within the output brick.
#ifdef TEMPORAL_COMPRESSION_BYTE
    neighbor_index = _cache_pos2idx(uvec3(neighbor_pos) / lod_width);
    return readEntryWithTemporalBitFromCache(decoded_brick_start_uint, lod_start + neighbor_index);
#else // TEMPORAL_COMPRESSION_NIBBLE
    return readEntryWithTemporalBitFromCache(decoded_brick_start_uint, neighbor_index);
#endif
}

#ifdef TEMPORAL_COMPRESSION_BYTE
uint _valueOfNeighborCacheTemporal(const uvec3 brick_pos, const uint local_lod_i, const uint lod_width, const int neighbor_i, const uint decoded_brick_start_uint, const uint lod_start, const uint delta) {
    // Find the position of the neighbor and convert it to a memory index.
    ivec3 neighbor_pos = ivec3(brick_pos) + neighbor[local_lod_i][neighbor_i] * int(delta) * int(lod_width);
    assertf(all(greaterThanEqual(neighbor_pos, ivec3(0))) && all(lessThan(neighbor_pos, ivec3(BRICK_SIZE))), "temporal delta voxel %v4i out of brick bounds", uvec4(neighbor_pos, lod_width));
    uint neighbor_index = _cache_pos2idx(uvec3(neighbor_pos));

    // In case the neighbor is not yet decoded on this level (this is the case if neighbor_index > pos_index <=> any
    // element of neighbor[local_lod_i][neighbor_i] is postive), the neighbor's parent's label has to be accessed
    // instead. The parent is at the lower multiple of (lod_width*8) position in the temporary decoding output.
    if (any(lessThan(neighbor[local_lod_i][neighbor_i], ivec3(0))))
        assert(false, "Access parent with temporal delta is forbitten, the previous parents do not exit anymore!");

    // Return index of neighbor or parent neighbor within the output brick.
    neighbor_index = _cache_pos2idx(uvec3(neighbor_pos) / lod_width); //test if right
    return readEntryWithTemporalBitFromCache(decoded_brick_start_uint, lod_start + neighbor_index);
}

void copyBrickTemporal(const uint decoded_brick_start_uint, const uint lod_start, const uint curr_lod, const uint target_lod, uint lod_width, const uint curr_index_step, const uint i, const uint time_step, const bool is_temporal_stop_bit, const uint non_temporal_stop_value, const uint output_size) {
    assert(is_temporal_stop_bit || non_temporal_stop_value != INVALID, "Copy brick temporal for the non temporal stop bit is only allowed with a valid label != INVALID");
    uint curr_brick_start = lod_start;
    uint curr_lod_width = lod_width;
    uint index_step = curr_index_step;
    uint lod_dim = (output_size / curr_lod_width);
    // fill the whole subtree with the prev values
    for (uint lod = curr_lod; lod <= target_lod; lod++) {
        for (uint n = i; n < i + curr_index_step; n += index_step) {
            uint current_index = curr_brick_start + _cache_pos2idx(enumBrickPos(n) / curr_lod_width);
            if (is_temporal_stop_bit) {
                uint label_wo_tmp_bit = readEntryWithTemporalBitFromCache(decoded_brick_start_uint, current_index);
                writeEntryToCache(decoded_brick_start_uint, current_index, label_wo_tmp_bit, time_step);
                writeEntryToOperationsCache(decoded_brick_start_uint, current_index, OP_TEMPORAL_STOP_BIT, time_step);
            } else {
                writeEntryToCache(decoded_brick_start_uint, current_index, non_temporal_stop_value, time_step);
                writeEntryToOperationsCache(decoded_brick_start_uint, current_index, OP_STOP_BIT, time_step);
            }
        }
        index_step /= 8;
        curr_lod_width /= 2;
        lod_dim = output_size / max(1u, curr_lod_width);
        curr_brick_start -= lod_dim * lod_dim * lod_dim;
    }
}
#endif

/** Fills the brick's cache region by setting all entries to value. */
void fillCSGVBrick(const uint decoded_brick_start_uint, const uint inv_lod, const uint value) {
    uint voxel_count = 1u << (3u * inv_lod);
    for(uint i = 0; i < voxel_count; i++) {
        writeEntryToCache(decoded_brick_start_uint, i, value);
    }
}

#if defined(TEMPORAL_COMPRESSION_BYTE) || defined(TEMPORAL_COMPRESSION_NIBBLE)
// TEMPORAL_COMRPESSION_NIBBLE uses the old non-temoporal cache layout without including all LOD levels
void fillCSGVBrick(const uint decoded_brick_start_uint, const uint inv_lod, const uint value, const uint time_step) {
    #ifdef TEMPORAL_COMPRESSION_NIBBLE
        uint voxel_count = 1u << (3u * inv_lod);
    #else
        const uint voxel_count = uint((1u << (3u * inv_lod)) * 8.f / 7.f) + 1;
    #endif
    for(uint i = 0; i < voxel_count; i++) {
        writeEntryToCache(decoded_brick_start_uint, i, value, time_step);
        writeEntryToOperationsCache(decoded_brick_start_uint, i, value, time_step);
    }
}

void fillCSGVBrickOperations(const uint decoded_brick_start_uint, const uint inv_lod, const uint value, const uint time_step) {
    #ifdef TEMPORAL_COMPRESSION_NIBBLE
        uint voxel_count = 1u << (3u * inv_lod);
    #else
        const uint voxel_count = uint((1u << (3u * inv_lod)) * 8.f / 7.f) + 1;
    #endif

    for(uint i = 0; i < voxel_count; i++) {
        writeEntryToOperationsCache(decoded_brick_start_uint, i, value, time_step);
    }
}
#else
void fillCSGVBrick(const uint decoded_brick_start_uint, const uint inv_lod, const uint value, const uint time_step) {
    uint voxel_count = 1u << (3u * inv_lod);

    for(uint i = 0; i < voxel_count; i++) {
        writeEntryToCache(decoded_brick_start_uint, i, value);
        writeEntryToOperationsCache(decoded_brick_start_uint, i, value);
    }
}
void fillCSGVBrickOperations(const uint decoded_brick_start_uint, const uint inv_lod, const uint value, const uint time_step) {
    uint voxel_count = 1u << (3u * inv_lod);

    for(uint i = 0; i < voxel_count; i++) {
        writeEntryToOperationsCache(decoded_brick_start_uint, i, value);
    }
}
#endif

/** Reset the brick's cache region to be used as output for a decompression. */
void resetCSGVBrick(const uint decoded_brick_start_uint, const uint inv_lod) {
#ifdef PALETTE_CACHE
    fillCSGVBrick(decoded_brick_start_uint, inv_lod, 0);
    // ToDo: do a for loop over full uints and set multiple elements to 0 at once
#else
    fillCSGVBrick(decoded_brick_start_uint, inv_lod, bitfieldInsert(INVALID, ~(g_time_step & 1u), 31, 1));
#endif
}

void resetCSGVBrick(const uint decoded_brick_start_uint, const uint inv_lod, uint time_step) {
    fillCSGVBrick(decoded_brick_start_uint, inv_lod, INVALID, time_step);
}

#endif // CACHE_MODE == CACHE_BRICKS

#ifdef TEMPORAL_COMPRESSION_BYTE
    #include "volcanite/compression/decoder/TemporalDecoderByte.glsl"
#elif defined(TEMPORAL_COMPRESSION_NIBBLE)
    #include "volcanite/compression/decoder/TemporalDecoderNibble.glsl"
#elif ENCODING_MODE == NIBBLE_ENC
    #include "volcanite/compression/decoder/NibbleDecoder.glsl"
#elif ENCODING_MODE == SINGLE_TABLE_RANS_ENC || ENCODING_MODE == DOUBLE_TABLE_RANS_ENC
    #include "volcanite/compression/decoder/RangeANSDecoder.glsl"
#elif ENCODING_MODE == WAVELET_MATRIX_ENC
    #include "volcanite/compression/decoder/WaveletMatrixDecoder.glsl"
#elif ENCODING_MODE == HUFFMAN_WM_ENC
    #include "volcanite/compression/decoder/HuffmanWMDecoder.glsl"
#else
    #error "unknown or no CSGV decoder specified in shader"
#endif

#endif // ifndef CSGV_READ_ONLY

#endif // COMPRESSED_SEGMENTATION_VOLUME_GLSL
