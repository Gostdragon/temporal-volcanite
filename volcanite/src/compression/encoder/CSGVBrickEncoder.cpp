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

#include "volcanite/compression/encoder/CSGVBrickEncoder.hpp"
#include "volcanite/compression/VolumeCompressionBase.hpp"
#include "volcanite/compression/memory_mapping.hpp"

#include "csgv_constants.incl"
#include "vvv/util/util.hpp"

namespace volcanite {

// a little table to help you keep track of all these gruesome variable names:
//      child_index the index of the child of a paraent in 0 - 7
//      lod_dim     the number of voxels in each dimension of the current LOD of a brick
//      lod_width   the step size of the current LOD brick entries in each dimension measured in voxels of the finest LOD
//      index_step  the step size between output voxels in the current LOD as a number of morton indices, considering that one step forward equals one voxel step in the finest LOD
uint32_t CSGVBrickEncoder::valueOfNeighbor(const MultiGridNode *grid, const MultiGridNode *parent_grid,
                                           const glm::uvec3 &brick_pos, const uint32_t child_index,
                                           const uint32_t lod_dim, const uint32_t brick_size,
                                           const int neighbor_i) {
    assert(lod_dim > 0);
    assert(child_index >= 0 && child_index < 8);
    // find the position of the neighbor
    glm::ivec3 neighbor_pos = glm::ivec3(brick_pos) + neighbor[child_index][neighbor_i];
    if (glm::any(glm::lessThan(neighbor_pos, glm::ivec3(0))) ||
        glm::any(glm::greaterThanEqual(neighbor_pos, glm::ivec3(static_cast<int>(lod_dim)))))
        return INVALID;

    // in case we want to access a neighbor that is not already existing on this level (neighbor_i > our_i or any element of neighbor[child_index][neighbor_i] is positive,
    // we have to look up the parent element.
    else if (glm::any(glm::greaterThan(neighbor[child_index][neighbor_i], glm::ivec3(0)))) {
        // technically, this computes the index on a wrong level of detail (if not in the finest one), but because Z-order is self-including, it works
        return parent_grid[voxel_pos2idx(glm::ivec3(brick_pos / 2u) + neighbor[child_index][neighbor_i],
                                         glm::uvec3(lod_dim / 2))]
            .label;
    }
    // otherwise, lookup the neighbor
    else {
        return grid[voxel_pos2idx(neighbor_pos, glm::uvec3(lod_dim))].label;
    }
}

// a little table to help you keep track of all these gruesome variable names:
//      child_index the index of the child of a parent in 0 - 7
//      lod_dim     the number of voxels in each dimension of the current LOD of a brick
//      lod_width   the step size of the current LOD brick entries in each dimension measured in voxels of the finest LOD
//      index_step  the step size between output voxels in the current LOD as a number of morton indices, considering that one step forward equals one voxel step in the finest LOD
uint32_t CSGVBrickEncoder::valueOfNeighborTemporal(const MultiGridNode *grid, const MultiGridNode *prev_grid, const MultiGridNode *parent_grid,
                                           const glm::uvec3 &brick_pos, const uint32_t child_index,
                                           const uint32_t lod_dim, const uint32_t lod_width, const glm::uvec3 volume_dim, const glm::uvec3 start,
                                           const int neighbor_i, uint32_t brick_size, const bool is_finest_lod, const uint32_t delta) {
    assert(lod_dim > 0);
    assert(child_index >= 0 && child_index < 8);
    // find the position of the neighbor
    glm::ivec3 neighbor_pos = glm::ivec3(brick_pos) + neighbor[child_index][neighbor_i] * static_cast<int>(delta);
    glm::ivec3 neighbor_pos_out_of_bounce_test = glm::ivec3(brick_pos * lod_width) + neighbor[child_index][neighbor_i] * static_cast<int>(lod_width);

    if (glm::any(glm::lessThan(neighbor_pos, glm::ivec3(0))) ||
        glm::any(glm::greaterThanEqual(neighbor_pos, glm::ivec3(static_cast<int>(lod_dim)))) ||
        glm::any(glm::greaterThanEqual(glm::uvec3(neighbor_pos_out_of_bounce_test) + start, volume_dim)))
        return INVALID;

    // in case we want to access a neighbor that is already overwritten during decoding (neighbor_i < our_i or any element of neighbor[child_index][neighbor_i] is negative,
    // we have to skip, because parent entry of previous time step does not exist in cache.
    else if (glm::any(glm::lessThan(neighbor[child_index][neighbor_i], glm::ivec3(0)))) {
        return INVALID;
    }

    uint32_t neighbor_idx = voxel_pos2idx(neighbor_pos, glm::uvec3(lod_dim));

    bool is_prev_neighbor_overwritten_by_stop_bit = parent_grid[voxel_pos2idx(glm::ivec3(brick_pos / 2u) + neighbor[child_index][neighbor_i], glm::uvec3(lod_dim / 2))].constant_subregion;

    // otherwise, check if neighbor is valid for temporal access
    // STOP bits can overwrite the content of the cache, therefore return the value set by the STOP bit instead of the previous value.
    bool temporal_only_on_finest_lod = false;
    if (temporal_only_on_finest_lod) {
        // access only values in finest LoD and values, that were not accessed in previous LoDs (every entry where all coordinates are not dividable by 2).
        if (isIdxTemporalValid(neighbor_pos, 1u) && !is_prev_neighbor_overwritten_by_stop_bit && is_finest_lod) {
            return prev_grid[neighbor_idx].label;
        } else if (is_prev_neighbor_overwritten_by_stop_bit && is_finest_lod)
            return grid[neighbor_idx].label;
        else
            return INVALID;
    } else {
        if (is_prev_neighbor_overwritten_by_stop_bit)
            return grid[neighbor_idx].label;
        else
            return prev_grid[neighbor_idx].label;
    }
}

uint32_t CSGVBrickEncoder::compareWithValueOfNeighborDeltaTemporal(const MultiGridNode *grid, const MultiGridNode *prev_grid, const MultiGridNode *parent_grid,
                                                                   const glm::uvec3 &brick_pos, uint32_t child_index, const uint32_t lod_dim, uint32_t lod_width,
                                                                   const glm::uvec3 volume_dim, const glm::uvec3 start, int neighbor_i, uint32_t value) {
    assert(lod_dim > 0);
    assert(child_index >= 0 && child_index < 8);

    for (uint32_t d = 2; d < 6; d++) {
        // find the position of the neighbor
        glm::ivec3 neighbor_pos = glm::ivec3(brick_pos) + neighbor[child_index][neighbor_i] * static_cast<int>(d);
        glm::ivec3 neighbor_pos_out_of_bounce_test = glm::ivec3(brick_pos * lod_width) + neighbor[child_index][neighbor_i] * static_cast<int>(d) * static_cast<int>(lod_width);

        if (glm::any(glm::lessThan(neighbor_pos, glm::ivec3(0))) ||
            glm::any(glm::greaterThanEqual(neighbor_pos, glm::ivec3(static_cast<int>(lod_dim)))) ||
            glm::any(glm::greaterThanEqual(glm::uvec3(neighbor_pos_out_of_bounce_test) + start, volume_dim)))
            continue;

        // in case we want to access a neighbor that is already overwritten during decoding (neighbor_i < our_i or any element of neighbor[child_index][neighbor_i] is negative,
        // we have to skip, because parent entry of previous time step does not exist in cache.
        else if (glm::any(glm::lessThan(neighbor[child_index][neighbor_i], glm::ivec3(0)))) {
            continue;
        }

        uint32_t neighbor_idx = voxel_pos2idx(neighbor_pos, glm::uvec3(lod_dim));

        bool is_prev_neighbor_overwritten_by_stop_bit = parent_grid[voxel_pos2idx(glm::ivec3(glm::uvec3(neighbor_pos) / 2u), glm::uvec3(lod_dim / 2))].constant_subregion;

        // otherwise, check if neighbor is valid for temporal access
        // STOP bits can overwrite the content of the cache, therefore return the value set by the STOP bit instead of the previous value.
        if (is_prev_neighbor_overwritten_by_stop_bit && grid[neighbor_idx].label == value || !is_prev_neighbor_overwritten_by_stop_bit && prev_grid[neighbor_idx].label == value)
            return d;
    }
    return 0;
}

bool CSGVBrickEncoder::isIdxTemporalValid(const glm::uvec3 pos, const uint32_t lod_width) {
    uint32_t previous_lod_with = lod_width * 2;
    return (pos.x % previous_lod_with != 0) || (pos.y % previous_lod_with != 0) || (pos.z % previous_lod_with != 0);
}

} // namespace volcanite