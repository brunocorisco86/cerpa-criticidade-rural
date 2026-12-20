export type UserRole = "PRODUTOR" | "OPERADOR_CERPA" | "ADMIN_COOP";
export type GeneratorType = "NONE" | "MANUAL" | "AUTO";
export type ActivityType = "AVICULTURA" | "SUINOCULTURA" | "PISCICULTURA";
export type StructureType = "ISOPAINEL" | "CORTINA" | "FECHADO" | "REVESTIDO" | "ESCAVADO";
export type StructureStatus = "ATIVO" | "VAZIO_SANITARIO";
export type OutageStatus =
  | "OPEN"
  | "ASSUMED"
  | "DISPATCHED"
  | "RESOLVED"
  | "REOPENED"
  | "CANCELLED";

export interface AuthSession {
  access_token: string;
  refresh_token: string;
  role: UserRole;
  full_name: string;
  user_id: number;
}

export interface Structure {
  id: number;
  consumer_unit_id: number;
  label: string | null;
  activity_type: ActivityType;
  structure_type: StructureType;
  status: StructureStatus;
  housing_date: string | null;
  animal_count: number | null;
  criticality_score: number;
  age_days: number | null;
}

export interface ConsumerUnit {
  id: number;
  user_id: number;
  uc_code: string;
  property_name: string;
  region_feeder: string | null;
  latitude: number | null;
  longitude: number | null;
  has_generator: GeneratorType;
  max_criticality: number;
  has_active_outage: boolean;
  active_outage_id: number | null;
  structures: Structure[];
}

export interface OutageReport {
  id: number;
  consumer_unit_id: number;
  uc_code: string;
  property_name: string;
  region_feeder: string | null;
  producer_name: string;
  producer_phone: string;
  has_generator: GeneratorType;
  status: OutageStatus;
  severity_note: string | null;
  criticality_snapshot: number;
  reported_at: string;
  dispatched_at: string | null;
  resolved_at: string | null;
}

export interface ScoreBreakdown {
  policy_version?: string;
  reference_date?: string;
  structure_id?: number;
  activity_type?: ActivityType | string;
  structure_type?: StructureType | string;
  status?: StructureStatus | string;
  base_weight?: number;
  age_days?: number | null;
  age_factor?: number;
  generator_multiplier?: number;
  outage_bonus?: number;
  final_score?: number;
}

export interface DashboardRankingItem {
  consumer_unit_id: number;
  uc_code: string;
  property_name: string;
  region_feeder: string | null;
  producer_name: string;
  producer_phone: string;
  latitude: number | null;
  longitude: number | null;
  has_generator: GeneratorType;
  criticality_score: number;
  has_active_outage: boolean;
  active_outage_id: number | null;
  active_outage_status: OutageStatus | null;
  active_outage_reported_at?: string | null;
  active_outage_assumed_at?: string | null;
  active_outage_dispatched_at?: string | null;
  active_outage_policy_version?: string | null;
  active_outage_breakdown?: ScoreBreakdown | null;
  structures: Structure[];
}

export interface DashboardSummary {
  total_units: number;
  critical_units: number;
  active_outages: number;
  dispatched_outages: number;
  items: DashboardRankingItem[];
}

export interface UserItem {
  id: number;
  cpf: string;
  full_name: string;
  phone: string;
  role: UserRole;
  is_active: boolean;
  external_id: string | null;
  created_at: string;
}

export interface CriticalityWeight {
  id: number;
  activity_type: ActivityType;
  structure_type: StructureType;
  base_weight: number;
  age_rules_json: Record<string, unknown>;
  updated_at: string;
}

export interface SystemSetting {
  key: string;
  value_json: unknown;
  description: string;
  is_sensitive: boolean;
  updated_at: string;
  value_type?: string | null;
  unit?: string | null;
  min_value?: number | null;
  max_value?: number | null;
}

export interface OutboxEntry {
  id: number;
  dedup_key: string;
  outage_report_id: number | null;
  status: string;
  attempts: number;
  max_attempts: number;
  last_error: string | null;
  next_attempt_at: string;
  created_at: string;
}

export interface ScoringSimulationScenario {
  uc_code: string;
  activity_type: ActivityType;
  structure_type: StructureType;
  has_generator: GeneratorType;
  current_score: number;
  simulated_score: number;
  delta: number;
}

export interface ScoringSimulationResponse {
  current_policy_version: string;
  candidate_policy_version: string;
  total_units_evaluated: number;
  avg_delta: number;
  scenarios: ScoringSimulationScenario[];
}

export interface CatalogEquivalence {
  total_checked: number;
  mismatches_count: number;
  equivalent: boolean;
  sample_mismatches: Array<Record<string, unknown>>;
}

export interface AuditLogItem {
  id: number;
  actor_user_id: number | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details_json: Record<string, unknown>;
  created_at: string;
}

export interface FeederOutageStat {
  region_feeder: string;
  outage_count: number;
  avg_duration_minutes: number | null;
}

export interface UnitRecurrenceStat {
  consumer_unit_id: number;
  uc_code: string;
  property_name: string;
  region_feeder: string | null;
  outage_count: number;
}

export interface HistorySummary {
  days: number;
  total_outages: number;
  resolved_outages: number;
  mttr_avg_minutes: number | null;
  mttr_p90_minutes: number | null;
  top_feeders: FeederOutageStat[];
  top_units: UnitRecurrenceStat[];
}

export interface CsvImportPreviewResult {
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  pii_columns_detected: string[];
  errors: Array<{ row_number: number; reason: string }>;
}

export interface CsvImportCommitResult {
  total_rows: number;
  users_created: number;
  units_upserted: number;
  structures_upserted: number;
  skipped_rows: number;
}

export interface OutageCluster {
  cluster_id: string;
  reason: string;
  region_feeder: string | null;
  outage_count: number;
  max_criticality: number;
  total_animals_at_risk: number;
  center_lat: number | null;
  center_lng: number | null;
  uc_codes: string[];
  outage_ids: number[];
  nearest_asset_code?: string | null;
  nearest_asset_type?: string | null;
  nearest_asset_name?: string | null;
  nearest_asset_distance_km?: number | null;
}

export interface GeoPoint {
  consumer_unit_id: number;
  uc_code: string;
  property_name: string;
  region_feeder: string | null;
  latitude: number;
  longitude: number;
  criticality_score: number;
  has_active_outage: boolean;
  has_generator: GeneratorType;
}

export interface ElectricalAsset {
  id: number;
  asset_type: "FEEDER" | "RECLOSER" | "FUSE_SWITCH" | "TRANSFORMER";
  code: string;
  name: string;
  parent_asset_id: number | null;
  latitude: number | null;
  longitude: number | null;
}

export interface GeoClustersResponse {
  min_outages: number;
  radius_km: number;
  window_minutes: number;
  clusters: OutageCluster[];
  points: GeoPoint[];
  assets: ElectricalAsset[];
}
