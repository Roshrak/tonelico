import assert from "node:assert/strict";
import test from "node:test";
import {
  AUTOMATIC_MODEL_IDS,
  candidateChainForClient,
  CLAUDE_CHAIN,
  classifyImplementation,
  documentAutoTier,
  findHighestOpusHighModel,
  isAistudioModel,
  isDisallowedGemini37Effort,
  MODEL_ROUTING_POLICY_VERSION,
  OPUS_CHAIN,
  routingDecision,
  selectModel,
  TIER_CANDIDATES,
  tierCandidatesForClient,
} from "../src/modelPolicy.js";
import { validateTaskObject } from "../src/studyValidation.js";

test("model routing policy v11 is per-client, Antigravity pool only, never aistudio-- IDs", () => {
  assert.equal(MODEL_ROUTING_POLICY_VERSION, "model-routing-v11");
  assert.deepEqual(CLAUDE_CHAIN, ["gemini-4-neon-xhigh", "gemini-4-hydrogen-xhigh"]);
  assert.deepEqual(OPUS_CHAIN, ["claude-opus-5-5-high", "claude-opus-4-6-thinking"]);
  assert.deepEqual(TIER_CANDIDATES, { fast: [...OPUS_CHAIN], reasoning: [...OPUS_CHAIN], expert: [...OPUS_CHAIN] });
  assert.ok(AUTOMATIC_MODEL_IDS.every((model) => !isAistudioModel(model) && !isDisallowedGemini37Effort(model) && !/sonnet/i.test(model)));
});

test("claude client routes gemini-4-neon-xhigh -> gemini-4-hydrogen-xhigh for every tier and stops when unavailable", () => {
  const disallowed = [
    "aistudio--gemini-4-neon-high",
    "aistudio--gemini-4-hydrogen-high",
    "aistudio--gemini-4-neon-xhigh",
    "aistudio--gemini-4-hydrogen-xhigh",
    "gemini-4-neon-high",
    "gemini-4-hydrogen-high",
    "claude-opus-5-5-high",
    "claude-opus-4-6-thinking",
    "claude-sonnet-4-6",
  ];
  for (const tier of ["fast", "reasoning", "expert"] as const) {
    assert.deepEqual(candidateChainForClient("claude", tier), ["gemini-4-neon-xhigh", "gemini-4-hydrogen-xhigh"]);
    const primary = selectModel(tier, new Set([...disallowed, "gemini-4-neon-xhigh", "gemini-4-hydrogen-xhigh"]), 0, undefined, "claude");
    assert.equal(primary?.model, "gemini-4-neon-xhigh");
    assert.equal(primary?.fallback_used, false);
    assert.deepEqual(primary?.candidate_chain, ["gemini-4-neon-xhigh", "gemini-4-hydrogen-xhigh"]);

    const secondary = selectModel(tier, new Set([...disallowed, "gemini-4-hydrogen-xhigh"]), 0, undefined, "claude");
    assert.equal(secondary?.model, "gemini-4-hydrogen-xhigh");
    assert.equal(secondary?.fallback_used, true);
    assert.equal(secondary?.fallback_reason, "primary_unavailable");

    // Neither Antigravity xHigh model is available: stop, never fall back to aistudio--, high, or Opus.
    assert.equal(selectModel(tier, new Set(disallowed), 0, undefined, "claude"), undefined);
    assert.equal(selectModel(tier, new Set(), 0, undefined, "claude"), undefined);
  }
  const decision = routingDecision("workhorse", ["bounded_routine_implementation"], "auto", "fast", "claude");
  assert.equal(decision.policy_version, "model-routing-v11");
  assert.equal(decision.client, "claude");
  assert.deepEqual(decision.candidate_chain, ["gemini-4-neon-xhigh", "gemini-4-hydrogen-xhigh"]);
});

test("hermes client selects the highest-version claude-opus High model from the live catalog, then claude-opus-4-6-thinking, no Sonnet", () => {
  const disallowed = [
    "aistudio--claude-opus-9-9-high",
    "aistudio--gemini-4-hydrogen-high",
    "claude-sonnet-4-6",
    "claude-sonnet-6-0-high",
    "gemini-4-neon-xhigh",
    "gemini-4-hydrogen-xhigh",
  ];
  // Current live catalog
  const currentCatalog = [...disallowed, "claude-opus-5-5-high", "claude-opus-4-6-thinking"];
  assert.equal(findHighestOpusHighModel(currentCatalog), "claude-opus-5-5-high");
  for (const tier of ["fast", "reasoning", "expert"] as const) {
    const primary = selectModel(tier, new Set(currentCatalog), 0, undefined, "hermes", currentCatalog);
    assert.equal(primary?.model, "claude-opus-5-5-high");
    assert.equal(primary?.fallback_used, false);
    assert.deepEqual(primary?.candidate_chain, ["claude-opus-5-5-high", "claude-opus-4-6-thinking"]);

    const fallback = selectModel(tier, new Set([...disallowed, "claude-opus-4-6-thinking"]), 0, "quota_fallback", "hermes", currentCatalog);
    assert.equal(fallback?.model, "claude-opus-4-6-thinking");
    assert.equal(fallback?.fallback_used, true);
    assert.equal(fallback?.fallback_reason, "quota_fallback");

    // Neither allowed Opus model left: stop, never Sonnet, never Gemini, never aistudio--.
    assert.equal(selectModel(tier, new Set(disallowed), 0, undefined, "hermes", currentCatalog), undefined);
  }

  // Newer Opus High in live catalog (numeric version comparison: 5-10 > 5-5, 6-0 > 5-10)
  const newerCatalog = [...disallowed, "claude-opus-5-5-high", "claude-opus-5-10-high", "claude-opus-6-0-high", "claude-opus-4-6-thinking"];
  assert.equal(findHighestOpusHighModel(newerCatalog), "claude-opus-6-0-high");
  assert.equal(findHighestOpusHighModel(["claude-opus-5-5-high", "claude-opus-5-10-high"]), "claude-opus-5-10-high");
  assert.deepEqual(tierCandidatesForClient("hermes", newerCatalog), {
    fast: ["claude-opus-6-0-high", "claude-opus-4-6-thinking"],
    reasoning: ["claude-opus-6-0-high", "claude-opus-4-6-thinking"],
    expert: ["claude-opus-6-0-high", "claude-opus-4-6-thinking"],
  });

  // When highest live Opus High is cooled down (present in catalogIds, absent from available), go straight to 4-6-thinking.
  const cooledDownAvailable = new Set([...disallowed, "claude-opus-5-5-high", "claude-opus-4-6-thinking"]);
  const afterExhaustion = selectModel("reasoning", cooledDownAvailable, 0, "quota_fallback", "hermes", newerCatalog);
  assert.equal(afterExhaustion?.model, "claude-opus-4-6-thinking");
  assert.equal(afterExhaustion?.fallback_used, true);
  assert.deepEqual(afterExhaustion?.candidate_chain, ["claude-opus-6-0-high", "claude-opus-4-6-thinking"]);

  // Catalog with only 4-6-thinking (no claude-opus-*-high at all) still falls back to 4-6-thinking.
  const onlyThinking = new Set([...disallowed, "claude-opus-4-6-thinking"]);
  const fallbackOnly = selectModel("expert", onlyThinking, 0, undefined, "hermes", onlyThinking);
  assert.equal(fallbackOnly?.model, "claude-opus-4-6-thinking");
  assert.equal(fallbackOnly?.fallback_used, true);
});

test("all other clients keep the current Opus chain (5.5 High -> 4.6 thinking) and stop when unavailable", () => {
  const otherPool = [
    "aistudio--gemini-4-hydrogen-high",
    "aistudio--gemini-4-neon-high",
    "gemini-4-neon-xhigh",
    "gemini-4-hydrogen-xhigh",
    "claude-sonnet-4-6",
    "claude-opus-6-0-high",
  ];
  for (const client of ["codex", "opencode", "default", undefined] as const) {
    for (const tier of ["fast", "reasoning", "expert"] as const) {
      const primary = selectModel(tier, new Set([...otherPool, "claude-opus-5-5-high", "claude-opus-4-6-thinking"]), 0, undefined, client);
      assert.equal(primary?.model, "claude-opus-5-5-high");
      assert.equal(primary?.fallback_used, false);
      assert.deepEqual(primary?.candidate_chain, ["claude-opus-5-5-high", "claude-opus-4-6-thinking"]);

      const secondary = selectModel(tier, new Set([...otherPool, "claude-opus-4-6-thinking"]), 0, undefined, client);
      assert.equal(secondary?.model, "claude-opus-4-6-thinking");
      assert.equal(secondary?.fallback_used, true);

      // Neither Opus 5.5 nor Opus 4.6 available: stop.
      assert.equal(selectModel(tier, new Set(otherPool), 0, undefined, client), undefined);
    }
  }
});

test("implementation routing profiles distinguish workhorse, deep reasoning, and high-risk debugging", () => {
  assert.equal(classifyImplementation({ title: "Fix form validation", objective: "Correct the component and test", target_state: "Test passes", allowed_paths: ["src/form.ts", "tests/form.test.ts"] }).tier, "fast");
  assert.equal(classifyImplementation({ title: "Migrate schema", objective: "Plan a database schema migration", target_state: "Compatibility preserved", allowed_paths: ["src/db.ts"] }).tier, "reasoning");
  assert.equal(classifyImplementation({ title: "Fix race", objective: "Reproduce a concurrency deadlock", target_state: "No data corruption", allowed_paths: ["src/queue.ts"] }).tier, "expert");
  assert.equal(classifyImplementation({ title: "Routine refactor", objective: "Rename bounded modules", target_state: "Tests pass", allowed_paths: Array.from({ length: 8 }, (_, index) => `src/${index}.ts`) }).tier, "reasoning");
});

test("document routing reserves expert escalation and classifies clerical work deterministically", () => {
  assert.equal(documentAutoTier("locator-map", 3000, 10, 1).tier, "fast");
  assert.equal(documentAutoTier("coverage-check", 1000, 1, 1).tier, "reasoning");
  assert.equal(documentAutoTier("table-normalize", 3000, 10, 2).tier, "reasoning");
  assert.equal(documentAutoTier("field-extract", 4001, 10, 1).tier, "reasoning");
});

test("legacy Study Herd task rejects Gemini 3.7 low and medium overrides", () => {
  for (const model of ["gemini-3.7-flash-low", "gemini-3.7-flash-medium"]) {
    const result = validateTaskObject({ task_id: "worker", role: "source-clerk", input_bundle: "inputs/source.md", scope: { source_id: "slide" }, acceptance: ["Grounded"], worker_model: model });
    assert.equal(result.valid, false);
    assert.ok(result.errors.includes("model_effort_not_allowed"));
  }
});
