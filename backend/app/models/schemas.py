from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


class BinaryStatus(BaseModel):
    name: str
    available: bool
    path: Optional[str] = None
    version: Optional[str] = None
    capabilities: list[str] = Field(default_factory=list)
    note: Optional[str] = None


class EngineHealthResponse(BaseModel):
    status: str
    ffmpeg: BinaryStatus
    ffprobe: BinaryStatus
    dovi_tool: BinaryStatus
    hdr10plus_tool: BinaryStatus
    hdr_processing_status: str
    hdr_capabilities: list[str]
    limitations: list[str]


class VideoStreamInfo(BaseModel):
    stream_index: int
    codec_name: Optional[str] = None
    codec_long_name: Optional[str] = None
    codec_profile: Optional[str] = None
    codec_level: Optional[str] = None
    codec_tag_string: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    coded_width: Optional[int] = None
    coded_height: Optional[int] = None
    aspect_ratio: Optional[str] = None
    orientation: str = "Unknown"
    is_4k_uhd: bool = False
    r_frame_rate: Optional[str] = None
    avg_frame_rate: Optional[str] = None
    fps: Optional[float] = None
    average_fps: Optional[float] = None
    frame_rate_mode: str = "Unknown"  # CFR / VFR / Unknown
    bitrate_bps: Optional[int] = None
    pixel_format: Optional[str] = None
    chroma_subsampling: Optional[str] = None
    bit_depth: Optional[int] = None
    duration_sec: Optional[float] = None
    frame_count: Optional[int] = None
    gop_keyframe_count: Optional[int] = None
    gop_avg_frames: Optional[float] = None
    gop_min_frames: Optional[int] = None
    gop_max_frames: Optional[int] = None
    keyframe_interval_sec: Optional[float] = None
    gop_sample_note: Optional[str] = None


class ColorInfo(BaseModel):
    color_primaries: Optional[str] = None
    color_transfer: Optional[str] = None
    color_space: Optional[str] = None  # matrix coefficients in FFprobe
    color_range: Optional[str] = None
    chroma_location: Optional[str] = None
    mastering_display_metadata: Optional[dict[str, Any]] = None
    max_cll: Optional[int] = None
    max_fall: Optional[int] = None
    side_data_types: list[str] = Field(default_factory=list)


class DolbyVisionInfo(BaseModel):
    detected: bool = False
    verified_by_bitstream: bool = False
    profile: Optional[str] = None
    level: Optional[str] = None
    rpu_present: Optional[bool] = None
    rpu_nalu_count_sampled: Optional[int] = None
    el_present: Optional[bool] = None
    bl_present: Optional[bool] = None
    bl_signal_compatibility_id: Optional[int] = None
    bl_signal_compatibility_label: Optional[str] = None
    container_box_found: Optional[str] = None  # dvcC / dvvC / dvwC
    compatibility_notes: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)


class HdrAnalysisInfo(BaseModel):
    detected_format: str  # SDR Rec.709, HDR10, HDR10+, HLG, Dolby Vision, Unknown / Unverified
    classification_status: str  # Verified, Unverified, Metadata Anomaly
    origin_assessment: str  # Original Source HDR / Unverified / SDR Native
    is_hdr: bool = False
    is_hdr10: bool = False
    is_hdr10_plus: bool = False
    is_hlg: bool = False
    is_dolby_vision: bool = False
    hdr10_plus_metadata_present: bool = False
    hdr10_plus_verified_frames: Optional[int] = None
    dolby_vision: DolbyVisionInfo = Field(default_factory=DolbyVisionInfo)
    evidence: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class AudioStreamInfo(BaseModel):
    stream_index: int
    codec_name: Optional[str] = None
    codec_long_name: Optional[str] = None
    bitrate_bps: Optional[int] = None
    sample_rate_hz: Optional[int] = None
    channels: Optional[int] = None
    channel_layout: Optional[str] = None
    duration_sec: Optional[float] = None


class Mp4BoxSummary(BaseModel):
    box_type: str
    offset: int
    size: int
    header_size: int
    children: list["Mp4BoxSummary"] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)


Mp4BoxSummary.model_rebuild()


class TrackSampleTableSummary(BaseModel):
    track_id: Optional[int] = None
    handler_type: Optional[str] = None
    handler_name: Optional[str] = None
    codec_boxes: list[str] = Field(default_factory=list)
    stts_entries: Optional[int] = None
    stsc_entries: Optional[int] = None
    stsz_sample_count: Optional[int] = None
    stco_chunk_count: Optional[int] = None
    stss_sync_sample_count: Optional[int] = None
    tref_types: list[str] = Field(default_factory=list)
    timescale: Optional[int] = None
    duration: Optional[int] = None
    duration_sec: Optional[float] = None


class ContainerInfo(BaseModel):
    format_name: Optional[str] = None
    format_long_name: Optional[str] = None
    is_isobmff: bool = False
    ftyp_major_brand: Optional[str] = None
    ftyp_minor_version: Optional[int] = None
    ftyp_compatible_brands: list[str] = Field(default_factory=list)
    moov_offset: Optional[int] = None
    moov_size: Optional[int] = None
    mdat_offset: Optional[int] = None
    mdat_size: Optional[int] = None
    fast_start: Optional[bool] = None
    track_count: int = 0
    tracks: list[TrackSampleTableSummary] = Field(default_factory=list)
    top_level_boxes: list[Mp4BoxSummary] = Field(default_factory=list)
    metadata_tags: dict[str, str] = Field(default_factory=dict)
    quicktime_keys: dict[str, str] = Field(default_factory=dict)
    timing_timescale: Optional[int] = None
    timing_duration_sec: Optional[float] = None
    parse_warnings: list[str] = Field(default_factory=list)


class SourceClassification(BaseModel):
    device_hint: str
    confidence: str
    indicators: list[str] = Field(default_factory=list)


class VideoAnalysisReport(BaseModel):
    id: str
    file_name: str
    file_path: str
    file_size_bytes: int
    sha256: str
    md5: str
    analyzed_at: str
    source_classification: SourceClassification
    video: Optional[VideoStreamInfo] = None
    color: Optional[ColorInfo] = None
    hdr: HdrAnalysisInfo
    audio_stream_count: int = 0
    audio_streams: list[AudioStreamInfo] = Field(default_factory=list)
    container: ContainerInfo
    recommendations: list[str] = Field(default_factory=list)


class AnalyzePathRequest(BaseModel):
    file_path: str
    gop_sample_frames: Optional[int] = None


class UploadInitRequest(BaseModel):
    file_name: str
    file_size: int
    total_chunks: int


class UploadInitResponse(BaseModel):
    upload_id: str
    chunk_size_bytes: int


class UploadCompleteRequest(BaseModel):
    upload_id: str
    gop_sample_frames: Optional[int] = None
