import type { ModelTier, ResolvedTier, RoutingDecision, RoutingProfile } from "./types.js";

export const MODEL_ROUTING_POLICY_VERSION = "model-routing-v13";

// Claude-only AIStudio2API routing policy (all Antigravity Tools links removed).
// Only Claude Code is permitted to use agy-control, routed to gemini-4-neon-medium on aistudio2api.
export const AISTUDIO_CHAIN = ["gemini-4-neon-medium"] as const;
export const CLAUDE_CHAIN = AISTUDIO_CHAIN;
export const DEFAULT_HERMES_OPUS_HIGH = "gemini-4-neon-medium";
export const HERMES_OPUS_FALLBACK = "gemini-4-neon-medium";
export const OPUS_CHAIN = [] as const;

export const TIER_CANDIDATES: Record<ResolvedTier, readonly string[]> = {
  fast: [...CLAUDE_CHAIN],
  reasoning: [...CLAUDE_CHAIN],
  expert: [...CLAUDE_CHAIN],
};

export const AUTOMATIC_MODEL_IDS = [...CLAUDE_CHAIN];
export const MANUAL_ONLY_MODEL_IDS = [
  "gemini-4-argon-high",
  "gemini-4-argon-medium",
  "gemini-4-argon-low",
  "gemini-3.8-flash-high",
];

export interface ModelSelection {
  model: string;
  candidate_index: number;
  fallback_used: boolean;
  fallback_reason?: "primary_unavailable" | "quota_fallback" | "timeout_fallback" | "model_selection_fallback";
  candidate_chain: string[];
}

export function normalizeClient(client?: string): string {
  const normalized = (client || "").trim().toLowerCase();
  return /^[a-z0-9][a-z0-9-]{0,31}$/.test(normalized) ? normalized : "default";
}

export function isAistudioModel(model: string): boolean {
  return /^aistudio--/i.test(model.trim());
}

function parseOpusHighVersion(modelId: string): number[] | undefined {
  const trimmed = modelId.trim();
  if (isAistudioModel(trimmed)) return undefined;
  const match = /^claude-opus-(\d+(?:[.-]\d+)*)-high$/i.exec(trimmed);
  if (!match) return undefined;
  return match[1].split(/[.-]/).map((part) => Number(part));
}

function compareVersionTuples(left: number[], right: number[]): number {
  const length = Math.max(left.length, right.length);
  for (let index = 0; index < length; index += 1) {
    const diff = (left[index] || 0) - (right[index] || 0);
    if (diff !== 0) return diff;
  }
  return left.length - right.length;
}

export function findHighestOpusHighModel(catalogIds?: Iterable<string>): string | undefined {
  if (!catalogIds) return undefined;
  let bestId: string | undefined;
  let bestVersion: number[] | undefined;
  for (const rawId of catalogIds) {
    const id = rawId.trim();
    const version = parseOpusHighVersion(id);
    if (!version) continue;
    const cmp = bestVersion ? compareVersionTuples(version, bestVersion) : 1;
    if (!bestVersion || cmp > 0 || (cmp === 0 && id.localeCompare(bestId || "") > 0)) {
      bestId = id;
      bestVersion = version;
    }
  }
  return bestId;
}

export function candidateChainForClient(client?: string, _tier: ResolvedTier = "fast", _catalogIds?: Iterable<string>): string[] {
  const normalized = normalizeClient(client);
  if (normalized === "claude") return [...CLAUDE_CHAIN];
  return [];
}

export function tierCandidatesForClient(client?: string, catalogIds?: Iterable<string>): Record<ResolvedTier, string[]> {
  return {
    fast: candidateChainForClient(client, "fast", catalogIds),
    reasoning: candidateChainForClient(client, "reasoning", catalogIds),
    expert: candidateChainForClient(client, "expert", catalogIds),
  };
}

export function isDisallowedGemini37Effort(model: string): boolean {
  return /^gemini-3\.[78]-flash-(?:low|medium)$/i.test(model.trim());
}

export function assertAllowedWorkerModel(model: string): void {
  if (isDisallowedGemini37Effort(model)) throw new Error("model_effort_not_allowed");
}

export function selectModel(
  tier: ResolvedTier,
  available: ReadonlySet<string>,
  startIndex = 0,
  trigger?: ModelSelection["fallback_reason"],
  client?: string,
  catalogIds?: Iterable<string>,
): ModelSelection | undefined {
  const candidateChain = candidateChainForClient(client, tier, catalogIds ?? available);
  for (let index = startIndex; index < candidateChain.length; index += 1) {
    const model = candidateChain[index];
    if (isAistudioModel(model) || !available.has(model)) continue;
    const fallbackUsed = index > 0;
    return {
      model,
      candidate_index: index,
      fallback_used: fallbackUsed,
      fallback_reason: fallbackUsed ? (trigger || "primary_unavailable") : undefined,
      candidate_chain: candidateChain,
    };
  }
  return undefined;
}

export interface ImplementationRoutingInput {
  title: string;
  objective: string;
  target_state: string;
  context?: string;
  allowed_paths: string[];
}

function routingText(input: ImplementationRoutingInput): string {
  return `${input.title} ${input.objective} ${input.target_state} ${input.context || ""}`.toLowerCase();
}

export function classifyImplementation(input: ImplementationRoutingInput): { profile: RoutingProfile; tier: ResolvedTier; risk: "low" | "medium" | "high"; reason_codes: string[] } {
  const text = routingText(input);
  const highRiskReasons = [
    [/\bsecurity\b|\bauth(?:entication|orization)?\b|\bpermission(?:s)?\b/, "security_boundary"],
    [/\bcrypto(?:graphy)?\b|\bsecret(?:s)?\b|\bcredential(?:s)?\b/, "sensitive_security"],
    [/\brace\b|\bconcurren(?:cy|t)\b|\bdeadlock\b|\bflaky\b|\bnondeterministic\b|hard.to.reproduce/, "concurrency_or_nondeterminism"],
    [/\bcorruption\b|\bdata.loss\b|\brollback\b/, "data_integrity"],
  ].filter(([pattern]) => (pattern as RegExp).test(text)).map(([, code]) => String(code));
  if (highRiskReasons.length) return { profile: "high_risk_debug", tier: "expert", risk: "high", reason_codes: highRiskReasons };

  const deepReasons = [
    [/\bmigration\b|\bschema\b|\bapi contract\b|\bpublic api\b/, "contract_or_migration"],
    [/\barchitecture\b|\barchitectural\b|\balgorithm\b/, "architecture_or_algorithm"],
    [/\bcross[- ](?:service|module)\b|\broot cause\b|\bresearch.to.code\b|\bpdf.to.code\b/, "cross_boundary_reasoning"],
  ].filter(([pattern]) => (pattern as RegExp).test(text)).map(([, code]) => String(code));
  if (input.allowed_paths.length >= 8) deepReasons.push("large_path_scope");
  if (deepReasons.length) return { profile: "deep_reasoning", tier: "reasoning", risk: "medium", reason_codes: deepReasons };
  return { profile: "workhorse", tier: "fast", risk: "low", reason_codes: ["bounded_routine_implementation"] };
}

export function routingDecision(
  profile: RoutingProfile,
  reasonCodes: string[],
  requestedTier: ModelTier,
  resolvedTier: ResolvedTier,
  client?: string,
  catalogIds?: Iterable<string>,
): RoutingDecision {
  const normalizedClient = normalizeClient(client);
  return {
    policy_version: MODEL_ROUTING_POLICY_VERSION,
    client: normalizedClient,
    profile,
    reason_codes: reasonCodes,
    requested_tier: requestedTier,
    resolved_tier: resolvedTier,
    candidate_chain: candidateChainForClient(normalizedClient, resolvedTier, catalogIds),
  };
}

export function documentAutoTier(role: string, evidenceTokens: number, evidenceItems: number, sourceCount: number): { tier: "fast" | "reasoning"; profile: RoutingProfile; reason_codes: string[] } {
  if (["cross-source-align", "contradiction-map", "coverage-check"].includes(role)) {
    return { tier: "reasoning", profile: "deep_reasoning", reason_codes: ["cross_source_or_coverage_role"] };
  }
  if (role === "table-normalize" && sourceCount > 1) {
    return { tier: "reasoning", profile: "deep_reasoning", reason_codes: ["multi_source_table"] };
  }
  if (evidenceTokens > 4000 || evidenceItems > 12) {
    return { tier: "reasoning", profile: "deep_reasoning", reason_codes: ["large_evidence_bundle"] };
  }
  return { tier: "fast", profile: "workhorse", reason_codes: ["bounded_clerical_role"] };
}
