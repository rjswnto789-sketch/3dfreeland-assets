// TypeScript declarations for 3dfreeland JS/TS SDK v2.0.0

export interface AssetSummary {
  id: string;
  name: string;
  name_en: string;
  category: string;
  triangles: number | null;
  dim_m: [number, number, number] | null;
  quality: number;
  formats: string[];
  license: string;
  usecases: string[];
  glb: string | null;
  page: string | null;
  match?: string[];
  suggested_because?: 'filters_relaxed' | 'query_or_filters_relaxed' | 'top_quality';
}

export interface SearchResponse {
  query: string;
  count: number;
  total_matches: number;
  results: AssetSummary[];
  filters?: Record<string, unknown>;
  parsed_max_triangles?: number;
  parsed_usecase?: string[];
  fallback?: boolean;
  suggestions?: AssetSummary[];
  did_you_mean?: Record<string, string>;
  corrected_query?: string;
  relaxed?: { level: number; dropped: string[] };
  hint?: string;
}

export interface AssetFile { format: string; filename: string; bytes: number; sha256: string | null; url: string; description?: string; }

export interface AssetDetail {
  id: string;
  name: string;
  name_en: string;
  category: { id: string; ko: string; en: string };
  license: { id: string; url: string; commercial: boolean; redistribution: boolean | null; attribution: string };
  specs: {
    dimensions_m: { x: number; y: number; z: number } | null;
    units: string;
    axes: string;
    origin: string;
    triangles: number | null;
    vertices: number | null;
    meshes: number | null;
    objects: number | null;
    materials: number | null;
    texture_resolution: string | null;
    texture_sets_count: number | null;
    texture_sets: string[];
    rigged: boolean;
    animations: unknown[];
    web_glb_bytes: number | null;
  };
  quality: { score: number; breakdown?: Record<string, number>; max?: Record<string, number> };
  usecases: string[];
  usecase_scores: Record<string, number>;
  formats: { list: string[]; extras?: string[]; has_stl?: boolean; has_zip?: boolean };
  download: {
    page_url: string | null;
    web_glb_url: string | null;
    preview_image_url: string | null;
    viewer_url: string | null;
    release_tag: string | null;
    release_url: string | null;
    files: AssetFile[];
  };
  tags: string[];
  description_ko: string;
  description_en: string;
  attribution_text: string;
  updated_at: string | null;
  similar?: AssetSummary[];
}

export interface ReadyResponse {
  asset: AssetSummary;
  chosen_format: string;
  download_url: string;
  download_kind: 'web_glb' | 'release' | 'release_complete' | 'page';
  sha256: string | null;
  bytes: number | null;
  filename: string | null;
  usecase: string | null;
  format_note: string | null;
  alternatives: { url: string; kind: string; label?: string; format?: string }[];
  license: { id: string; url: string; commercial: boolean; attribution_text: string };
  usage_snippets: { threejs?: string; blender?: string; python_trimesh?: string; curl?: string; slicer?: string; attribution: string };
  specs: { dimensions_m: [number, number, number] | null; triangles: number | null; axes: string };
  next_options: string[];
  ready: true;
  fallback: boolean;
  warning?: string;
  search_meta: { picked_by: string; candidates?: string[] };
}

export interface BatchResponse {
  count: number;
  items: (AssetSummary & { commercial: boolean; files: { format: string; filename?: string; url: string; bytes?: number; sha256?: string; kind?: string; note?: string }[]; attribution_text: string })[];
  download_manifest: { generated_at: string; file_count: number; total_bytes: number; license: string; attribution_required: boolean; files: { id: string; format: string; filename: string; url: string; bytes: number; sha256?: string }[] };
  not_found: { id: string; did_you_mean: string[] }[];
  query?: { query: string; fallback: boolean };
}

export interface LicenseResponse {
  asset_id: string | null;
  title: string;
  title_en: string;
  author: string;
  source_url: string;
  license: { id: string; name: string; url: string; commercial: boolean; redistribution: boolean | null; share_alike: boolean | null; attribution_required: boolean; rights_verified: boolean | null; share_alike_notice?: string };
  use_case: string;
  allowed: { commercial_use: boolean; redistribution: boolean; modify: boolean; commercial_summary: string };
  obligations: string[];
  restrictions: string[];
  attribution: { plain_ko: string; plain_en: string; html: string; markdown: string; short_credit: string; modified_notice: string; include_in_readme: boolean };
  modified: boolean;
  notes: string[];
}

export interface GeometryResult {
  ok: boolean;
  executed: boolean;
  output_path?: string;
  output_base64?: string;
  filename?: string;
  bytes_in?: number;
  bytes_out?: number;
  triangles_in?: number | null;
  triangles_out?: number | null;
  dimensions_m?: { x: number; y: number; z: number } | null;
  z_min?: number | null;
  stats?: Record<string, unknown>;
  diagnosis_and_repair?: { changed: boolean; operations: string[]; before: Record<string, unknown>; after: Record<string, unknown>; bytes_before: number; bytes_after: number };
  notes?: string[];
  error?: string;
  local_command?: string;
  [k: string]: unknown;
}

export interface ConvertOptions { input_format?: 'glb' | 'obj' | 'stl'; output_path?: string; include_mtl?: boolean; mode?: 'auto' | 'command_only'; asset_id?: string; url?: string; }
export interface OptimizeOptions extends ConvertOptions { preset?: 'mobile-game' | 'web' | 'vr-ar' | 'pc-game' | 'archviz' | 'render' | '3d-printing'; target_triangles?: number; ratio?: number; output_format?: 'glb' | 'obj' | 'stl'; keep_textures?: boolean; }
export interface RepairOptions extends ConvertOptions { output_format?: 'glb' | 'obj' | 'stl'; floor_to_zero?: boolean; center_xy?: boolean; recompute_normals?: boolean; weld?: boolean; fix_winding?: boolean; remove_degenerate?: boolean; }

export interface SearchOptions { category?: string; license?: string; format?: string; module_spec?: string; usecase?: string; max_triangles?: number; limit?: number; sort?: 'relevance' | 'quality' | 'triangles_asc' | 'triangles_desc' | 'newest'; }
export interface ReadyOptions { usecase?: string; format?: string; license?: string; max_triangles?: number; module_spec?: string; assetId?: string; }

export interface DownloadResult { ok: true; asset_id: string; format: string; path: string; bytes: number; sha256: string; sha256_expected: string | null; verified: boolean | null; url: string; }

export interface McpTool { name: string; title?: string; description: string; inputSchema: Record<string, unknown>; annotations?: Record<string, boolean>; }

export class Client {
  constructor(opts?: { dataUrl?: string; data?: unknown; io?: unknown });
  dataUrl: string;
  core: DFCore;
  init(): Promise<Client>;
  assetCount(): Promise<number>;
  categories(): Promise<{ id: string; ko: string; en: string; count: number }[]>;
  usecases(): Promise<{ id: string; ko: string; en: string; description: string }[]>;
  tools(): Promise<McpTool[]>;
  callTool(name: string, args?: Record<string, unknown>): Promise<any>;
  search(query: string, opts?: SearchOptions): Promise<SearchResponse>;
  get(assetId: string, opts?: { includeSimilar?: boolean; maxDescriptionChars?: number }): Promise<AssetDetail>;
  ready(query: string, opts?: ReadyOptions): Promise<ReadyResponse>;
  batch(opts?: { ids?: string[]; query?: string; limit?: number; formats?: string[]; [k: string]: unknown }): Promise<BatchResponse>;
  license(assetIdOrOpts?: string | Record<string, unknown>, opts?: Record<string, unknown>): Promise<LicenseResponse>;
  convert(inputPath: string | null, outputFormat: 'glb' | 'obj' | 'stl', opts?: ConvertOptions): Promise<GeometryResult>;
  optimize(inputPath: string | null, opts?: OptimizeOptions): Promise<GeometryResult>;
  repair(inputPath: string | null, opts?: RepairOptions): Promise<GeometryResult>;
  download(assetId: string, format?: string, outputPath?: string | null, opts?: Record<string, unknown>): Promise<DownloadResult>;
  mcpHttp(endpoint: string): MCPHttpClient;
}

export class MCPHttpClient {
  constructor(endpoint: string, timeoutMs?: number);
  initialize(): Promise<{ protocolVersion: string; serverInfo: { name: string; version: string } } | null>;
  listTools(): Promise<McpTool[]>;
  callTool(name: string, args?: Record<string, unknown>): Promise<any>;
}

export class DFCore {
  constructor(opts?: { dataUrl?: string; data?: unknown; io?: unknown });
  dataUrl: string;
  getData(force?: boolean): Promise<any>;
  idx(): Promise<{ data: any; byId: Map<string, any>; catLookup: Map<string, string> }>;
  tools(data: any): McpTool[];
  callTool(name: string, args?: Record<string, unknown>): Promise<any>;
}

export class GeoError extends Error {}
export class Part { constructor(positions: number[][], indices: number[], normals?: number[][] | null, uvs?: number[][] | null, name?: string, material?: string | null); positions: number[][]; indices: number[]; normals: number[][] | null; uvs: number[][] | null; name: string; material: string | null; triCount(): number; }
export const PRESETS: Record<string, { targetTriangles?: number; ratio?: number; weld?: boolean; note: string }>;
export const ALLOWED_FORMATS: string[];
export const SDK_VERSION: string;
export const DEFAULT_ASSETS_URL: string;
export const SERVER_VERSION: string;
export const PROTOCOL_VERSION: string;
export function makeNodeIO(): unknown;
export default Client;
