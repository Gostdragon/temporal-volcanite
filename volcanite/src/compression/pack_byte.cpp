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

#include "volcanite/compression/pack_byte.hpp"

#include <cassert>

namespace volcanite {

/**
 * Returns the entry_id-th 8 bit entry from the memory block starting at v[start].
 * Note that start counts in elements of size uint32_t and entry_id counts in elements of 8 bit size.
 */
uint32_t read8Bit(const uint32_t *v, const size_t start, const size_t entry_id) {
    // we packed into the highest bits first: one uint contains the indices [0000000011111111 ... 33333333]
    // assert(start + entry_id / 4 < v.size() && "trying to unpack element out of bounds");
    const int shift = 24 - 8 * static_cast<int>(entry_id % 4);
    return (v[start + entry_id / 4] >> shift) & 0xFFu;
    //    return (v[start + entry_id / 4] & (0xFF000000u >> shift)) >> (24 - shift); // first entry in lower bits
}

/**
 * Returns the entry_id-th 8 bit entry from the memory block starting at v[start].
 * Note that start counts in elements of size uint32_t and entry_id counts in elements of 8 bit size.
 */
uint32_t read8Bit(const std::vector<uint32_t> &v, const size_t start, const size_t entry_id) {
    // we packed into the highest bits first: one uint contains the indices [0000000011111111 ... 33333333]
    assert(start + entry_id / 4 < v.size() && "trying to unpack element out of bounds");
    const int shift = 24 - 8 * static_cast<int>(entry_id % 4);
    return (v[start + entry_id / 4] >> shift) & 0xFFu;
}

/**
 * Writes the value value8bit to the entry_id-th position in v, offset by start uint32_t elements.
 */
void write8Bit(uint32_t *v, const std::size_t start, const std::size_t entry_id, const uint32_t value8bit) {
    assert(value8bit < 256 && "value must be within 8 bit range");

    const int shift = 24 - 8 * static_cast<int>(entry_id % 4);
    // erase bits at position
    v[start + entry_id / 4] &= ~(0xFFu << shift);
    // add 8 bit bits to position
    v[start + entry_id / 4] |= value8bit << shift;
}

/**
 * Writes the value value8bit to the entry_id-th position in v, offset by start uint32_t elements.
 */
void write8Bit(std::vector<uint32_t> &v, const std::size_t start, const std::size_t entry_id, const uint32_t value8bit) {
    assert(value8bit < 256 && "value must be within 4 bit range");
    assert(start + entry_id / 4 < v.size() && "trying to write element out of bounds");

    const int shift = 24 - 8 * static_cast<int>(entry_id % 4);
    // erase bits at position
    v[start + entry_id / 4] &= ~(0xFFu << shift);
    // add 8 bit bits to position
    v[start + entry_id / 4] |= value8bit << shift;
}

/**
 * Squeezes 8bit elements into one uint32_t element respectively starting with first up to the element before last.
 * If the number of elements is not divided evenly, the last resulting element does not contain all entries, i.e. is padded.
 * @return the number of 8bit elements that were squeezed
 */
uint32_t pack8Bit(std::vector<uint32_t> &v, const std::size_t start, const std::size_t end) {
    // iterate over all 32 bit elements, pack them into 8 bit elements in the same array
    std::size_t i = start;
    for (; i < end; i++) {
        write8Bit(v.data(), start, i, v[i]);
    }
    // round up: how many elements did we write divided by packing factor
    const std::size_t new_size = (i - start + 3) / 4;

    // resize the vector (this won't change the capacity / reserve a new array)
    v.erase(v.begin() + static_cast<long>(start + new_size), v.begin() + static_cast<long>(end));
    return new_size;
}

} // namespace volcanite
