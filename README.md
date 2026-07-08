# Temporal Volcanite Segmentation Volume Renderer

Compression and rendering of temporal segmentation volume time series. This work is based on the non-temporal
segmentation volume compression and rendering from Piochowiak et al. (https://arxiv.org/abs/2308.16619).

This program was created as part of my master thesis at KIT (Karlsruhe Institute of Technology, Germany), Computer
Graphics Group in 2026.

# Abstract

Voxel-based segmentation volumes are large volumes that store a segment label per voxel and are fundamental for the
interactive exploration and analysis of complex structures. The memory needed to store such large volumes can be reduced
by exploiting their properties. Such volumes often consist of multiple time steps that form a time series. The temporal
coherence introduced by the time series can be further used to reduce the size. Existing compression work achieves
strong compression and interactive exploration of segmentation volumes using an operation stream and subsequent rANS
encoding, but do not take advantage of temporal coherence. Additionally, exploring segmentation time series volumes
introduces the visibility problem, which describes masked parts of the volume, which become visible through camera
motion or changes in the data over multiple time steps. In this thesis, an approach for temporally compressing
segmentation volume time series is presented with the goal of further reducing the compressed size and decreasing the
influence of the visibility problem by using temporal operations and keyframes. The calculation of the rANS encoding
tables for the later rANS encoding of the operation stream can be sped up by using a limited number of time steps. These
extensions reduce the compressed size for all evaluated data sets while also reducing the time needed to calculate the
rANS table. The influence of the visibility problem is reduced while keeping the increase in compressed size to a
minimum. The extensions are evaluated for different data sets in terms of compressed size, prepass time, and frame
generation time.

![Renderer Preview Image Second Frame](doc/spherical_newpheno_local_0001.jpg)
![Renderer Preview Image Last Frame ](doc/spherical_newpheno_local_0119.jpg)