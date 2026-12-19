export interface BinaryStatus {
  name: string;
  available: boolean;
  path?: string | null;
  version?: string | null;
  capabilities: string[];
  note?: string | null;
}

export interface EngineHealthResponse {
  status: string;
  ffmpeg: BinaryStatus;
  ffprobe: BinaryStatus;
  dovi_tool: BinaryStatus;
  hdr10plus_tool: BinaryStatus;
  hdr_processing_status: string;
  hdr_capabilities: string[];
  limitations: string[];
}

export interface VideoStreamInfo {
  stream_index: number;
  codec_name?: string | null;
  codec_long_name?: string | null;
  codec_profile?: string | null;
  codec_level?: string | null;
  codec_tag_string?: string | null;
  width?: number | null;
  height?: number | null;
  coded_width?: number | null;
  coded_height?: number | null;
  aspect_ratio?: string | null;
  orientation: string;
  is_4k_uhd: boolean;
  r_frame_rate?: string | null;
  avg_frame_rate?: string | null;
  fps?: number | null;
  average_fps?: number | null;
  frame_rate_mode: string;
  bitrate_bps?: number | null;
  pixel_format?: string | null;
  chroma_subsampling?: string | null;
  bit_depth?: number | null;
  duration_sec?: number | null;
  frame_count?: number | null;
  gop_keyframe_count?: number | null;
  gop_avg_frames?: number | null;
  gop_min_frames?: number | null;
  gop_max_frames?: number | null;
  keyframe_interval_sec?: number | null;
  gop_sample_note?: string | null;
}

export interface ColorInfo {
  color_primaries?: string | null;
  color_transfer?: string | null;
  color_space?: string | null;
  color_range?: string | null;
  chroma_location?: string | null;
  mastering_display_metadata?: Record<string, unknown> | null;
  max_cll?: number | null;
  max_fall?: number | null;
  side_data_types: string[];
}

export interface DolbyVisionInfo {
  detected: boolean;
  verified_by_bitstream: boolean;
  profile?: string | null;
  level?: string | null;
  rpu_present?: boolean | null;
  rpu_nalu_count_sampled?: number | null;
  el_present?: boolean | null;
  bl_present?: boolean | null;
  bl_signal_compatibility_id?: number | null;
  bl_signal_compatibility_label?: string | null;
  container_box_found?: string | null;
  compatibility_notes: string[];
  evidence: string[];
}

export interface HdrAnalysisInfo {
  detected_format: string;
  classification_status: string;
  origin_assessment: string;
  is_hdr: boolean;
  is_hdr10: boolean;
  is_hdr10_plus: boolean;
  is_hlg: boolean;
  is_dolby_vision: boolean;
  hdr10_plus_metadata_present: boolean;
  hdr10_plus_verified_frames?: number | null;
  dolby_vision: DolbyVisionInfo;
  evidence: string[];
  warnings: string[];
}

export interface AudioStreamInfo {
  stream_index: number;
  codec_name?: string | null;
  codec_long_name?: string | null;
  bitrate_bps?: number | null;
  sample_rate_hz?: number | null;
  channels?: number | null;
  channel_layout?: string | null;
  duration_sec?: number | null;
}

export interface Mp4BoxSummary {
  box_type: string;
  offset: number;
  size: number;
  header_size: number;
  children: Mp4BoxSummary[];
  details: Record<string, unknown>;
}

export interface TrackSampleTableSummary {
  track_id?: number | null;
  handler_type?: string | null;
  handler_name?: string | null;
  codec_boxes: string[];
  stts_entries?: number | null;
  stsc_entries?: number | null;
  stsz_sample_count?: number | null;
  stco_chunk_count?: number | null;
  stss_sync_sample_count?: number | null;
  tref_types: string[];
  timescale?: number | null;
  duration?: number | null;
  duration_sec?: number | null;
}

export interface ContainerInfo {
  format_name?: string | null;
  format_long_name?: string | null;
  is_isobmff: boolean;
  ftyp_major_brand?: string | null;
  ftyp_minor_version?: number | null;
  ftyp_compatible_brands: string[];
  moov_offset?: number | null;
  moov_size?: number | null;
  mdat_offset?: number | null;
  mdat_size?: number | null;
  fast_start?: boolean | null;
  track_count: number;
  tracks: TrackSampleTableSummary[];
  top_level_boxes: Mp4BoxSummary[];
  metadata_tags: Record<string, string>;
  quicktime_keys: Record<string, string>;
  timing_timescale?: number | null;
  timing_duration_sec?: number | null;
  parse_warnings: string[];
}

export interface SourceClassification {
  device_hint: string;
  confidence: string;
  indicators: string[];
}

export interface VideoAnalysisReport {
  id: string;
  file_name: string;
  file_path: string;
  file_size_bytes: number;
  sha256: string;
  md5: string;
  analyzed_at: string;
  source_classification: SourceClassification;
  video?: VideoStreamInfo | null;
  color?: ColorInfo | null;
  hdr: HdrAnalysisInfo;
  audio_stream_count: number;
  audio_streams: AudioStreamInfo[];
  container: ContainerInfo;
  recommendations: string[];
}

export interface AnalysisListItem {
  id: string;
  file_name: string;
  file_path: string;
  file_size: number;
  sha256: string;
  md5: string;
  container_format: string;
  width?: number | null;
  height?: number | null;
  fps?: number | null;
  codec?: string | null;
  bit_depth?: number | null;
  hdr_format: string;
  hdr_status: string;
  is_dolby_vision: boolean;
  dv_profile?: string | null;
  source_hint?: string | null;
  created_at: string;
}

export interface HistoryItem {
  id: string;
  analysis_id?: string | null;
  operation_type: string;
  method_name?: string | null;
  status: string;
  input_file: string;
  input_size: number;
  output_file?: string | null;
  output_size: number;
  details: Record<string, unknown>;
  created_at: string;
}

export interface DashboardResponse {
  engine: EngineHealthResponse;
  stats: {
    analyzed_videos_count: number;
    processed_videos_count: number;
    total_original_bytes: number;
    total_optimized_bytes: number;
    hdr_distribution: { hdr_format: string; count: number }[];
    method_test_stats: {
      method_name: string;
      total_tests: number;
      preserved_count: number;
      hdr_preserved_count: number;
      dv_preserved_count: number;
    }[];
  };
  recent_history: HistoryItem[];
  phase_status: Record<string, string>;
}

export interface AppSettings {
  host: string;
  port: number;
  max_upload_size_mb: number;
  chunk_size_mb: number;
  gop_sample_frames: number;
  ffmpeg_path?: string | null;
  ffprobe_path?: string | null;
  dovi_tool_path?: string | null;
  hdr10plus_tool_path?: string | null;
  output_dir: string;
  temp_dir: string;
  auto_cleanup_temp: boolean;
  supported_extensions: string[];
}

export type NavSection =
  | 'dashboard'
  | 'analyzer'
  | 'hdr'
  | 'optimizer'
  | 'patcher'
  | 'testlab'
  | 'batch'
  | 'history'
  | 'settings';
