import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { loadConfig } from "../src/config.js";
import { CapacityWaitTimeout } from "../src/capacityController.js";
import { TaskOrchestrator, type WorkflowExecutionContext, type WorkflowTaskExecutor, type WorkflowTaskResult } from "../src/orchestrator.js";
import type { AgyOutcome, AgyRunnerLike, RunnerJob } from "../src/runner.js";
import type { RunManager } from "../src/runManager.js";

function delay(milliseconds: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, milliseconds);
    const abort = () => { clearTimeout(timer); reject(new Error("cancelled")); };
    if (signal.aborted) abort(); else signal.addEventListener("abort", abort, { once: true });
  });
}

class FakeExecutor implements WorkflowTaskExecutor {
  active = 0;
  peak = 0;
  calls = new Map<string, number>();

  capabilities(): Record<string, unknown> { return { task_kinds: ["analysis", "research", "validation", "testing"], structured_results: true }; }

  async execute(task: { task_id: string; objective: string; attempts: number }, context: WorkflowExecutionContext): Promise<WorkflowTaskResult> {
    this.active += 1; this.peak = Math.max(this.peak, this.active); this.calls.set(task.task_id, (this.calls.get(task.task_id) || 0) + 1);
    try {
      context.reportProgress(25, "working");
      await delay(task.objective.includes("slow") ? 250 : 30, context.signal);
      if (task.objective.includes("flaky") && task.attempts === 1) return { status: "failed", summary: "transient worker error", retryable: true };
      return { status: "succeeded", summary: `${task.task_id} complete`, detailed_output: JSON.stringify({ dependencies: Object.keys(context.dependency_results) }), confidence: 0.9, usage: { input_tokens: 10, output_tokens: 5, total_tokens: 15 } };
    } finally { this.active -= 1; }
  }

  async cancel(): Promise<void> {}
}

function managerStub(): RunManager { return {} as RunManager; }

test("workflow runs independent tasks in parallel, then respects dependencies and aggregates results", async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), "agy-orchestrator-"));
  const executor = new FakeExecutor();
  const config = loadConfig({ root, orchestrationMaxTasks: 8, orchestrationMaxParallel: 2, orchestrationMaxDepth: 3, orchestrationMaxAttempts: 3 });
  const orchestrator = new TaskOrchestrator(managerStub(), { config, executor });
  const started = await orchestrator.start({ repo_root: root, title: "parallel graph", tasks: [
    { task_id: "a", kind: "analysis", title: "A", objective: "independent A" },
    { task_id: "b", kind: "research", title: "B", objective: "independent B" },
    { task_id: "c", kind: "validation", title: "C", objective: "after dependencies", depends_on: ["a", "b"] },
  ] });
  const finished = await orchestrator.wait(String(started.workflow_id), 10);
  assert.equal(finished.state, "succeeded");
  assert.equal(executor.peak, 2);
  const report = await orchestrator.report(String(started.workflow_id));
  assert.equal((report.aggregate as any).succeeded, 3);
  assert.match(String((report.task_results as any).c.result.detailed_output), /a.*b|b.*a/);
  const stored = await fs.stat(path.join(root, "orchestration", "workflows", `${started.workflow_id}.json`));
  assert.ok(stored.isFile());
  await orchestrator.shutdown();
});

test("workflow supports retries, dynamic child tasks, priorities, and cycle safeguards", async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), "agy-orchestrator-"));
  const executor = new FakeExecutor();
  const config = loadConfig({ root, orchestrationMaxTasks: 8, orchestrationMaxParallel: 1, orchestrationMaxDepth: 2, orchestrationMaxAttempts: 3 });
  const orchestrator = new TaskOrchestrator(managerStub(), { config, executor });
  const started = await orchestrator.start({ repo_root: root, title: "recovery graph", tasks: [{ task_id: "flaky", kind: "analysis", title: "Flaky", objective: "flaky", max_attempts: 2 }] });
  const added = await orchestrator.addTasks({ workflow_id: String(started.workflow_id), parent_task_id: "flaky", tasks: [{ task_id: "child", kind: "testing", title: "Child", objective: "child", depends_on: ["flaky"], priority: 10 }] });
  assert.deepEqual(added.added_task_ids, ["child"]);
  const finished = await orchestrator.wait(String(started.workflow_id), 10);
  assert.equal(finished.state, "succeeded");
  assert.equal(executor.calls.get("flaky"), 2);
  await assert.rejects(() => orchestrator.start({ repo_root: root, title: "cycle", tasks: [
    { task_id: "x", kind: "analysis", title: "X", objective: "x", depends_on: ["y"] },
    { task_id: "y", kind: "analysis", title: "Y", objective: "y", depends_on: ["x"] },
  ] }), /cycle/i);
  await orchestrator.shutdown();
});

test("workflow cancellation aborts active work without affecting persisted control state", async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), "agy-orchestrator-"));
  const executor = new FakeExecutor();
  const config = loadConfig({ root, orchestrationMaxTasks: 4, orchestrationMaxParallel: 1, orchestrationMaxDepth: 1, orchestrationMaxAttempts: 2 });
  const orchestrator = new TaskOrchestrator(managerStub(), { config, executor });
  const started = await orchestrator.start({ repo_root: root, title: "cancel graph", tasks: [{ task_id: "slow", kind: "analysis", title: "Slow", objective: "slow work" }] });
  await delay(20, new AbortController().signal);
  const cancelled = await orchestrator.cancel(String(started.workflow_id));
  assert.equal(cancelled.state, "cancelled");
  const report = await orchestrator.report(String(started.workflow_id));
  assert.equal((report.task_results as any).slow.state, "cancelled");
  await orchestrator.shutdown();
});

test("a capacity wait timeout requeues the task without spending its attempt budget", async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), "agy-orchestrator-"));
  class BusyThenFreeExecutor extends FakeExecutor {
    override async execute(task: { task_id: string; objective: string; attempts: number }, context: WorkflowExecutionContext): Promise<WorkflowTaskResult> {
      if ((this.calls.get(task.task_id) || 0) === 0) {
        this.calls.set(task.task_id, 1);
        throw new CapacityWaitTimeout("Timed out waiting for shared reasoning capacity");
      }
      return super.execute(task, context);
    }
  }
  const executor = new BusyThenFreeExecutor();
  const config = loadConfig({ root, orchestrationMaxTasks: 4, orchestrationMaxParallel: 1, orchestrationMaxDepth: 2, orchestrationMaxAttempts: 1 });
  const orchestrator = new TaskOrchestrator(managerStub(), { config, executor });
  const started = await orchestrator.start({ repo_root: root, title: "busy tier", tasks: [{ task_id: "busy", kind: "analysis", title: "Busy", objective: "busy", max_attempts: 1 }] });
  const finished = await orchestrator.wait(String(started.workflow_id), 10);
  assert.equal(finished.state, "succeeded");
  assert.equal(executor.calls.get("busy"), 2);
  await orchestrator.shutdown();
});

test("a failed task always records why it failed", async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), "agy-orchestrator-"));
  class SilentFailureExecutor extends FakeExecutor {
    override async execute(): Promise<WorkflowTaskResult> {
      return { status: "failed", summary: "" };
    }
  }
  const config = loadConfig({ root, orchestrationMaxTasks: 4, orchestrationMaxParallel: 1, orchestrationMaxDepth: 2, orchestrationMaxAttempts: 1 });
  const orchestrator = new TaskOrchestrator(managerStub(), { config, executor: new SilentFailureExecutor() });
  const started = await orchestrator.start({ repo_root: root, title: "silent failure", tasks: [{ task_id: "silent", kind: "analysis", title: "Silent", objective: "silent" }] });
  const finished = await orchestrator.wait(String(started.workflow_id), 10);
  assert.equal(finished.state, "failed");
  const report = await orchestrator.report(String(started.workflow_id));
  assert.match(String((report.task_results as any).silent.last_error), /without a reason/);
  await orchestrator.shutdown();
});

test("a task that never gets AGY capacity fails after a bounded number of waits", async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), "agy-orchestrator-"));
  class SaturatedExecutor extends FakeExecutor {
    override async execute(): Promise<WorkflowTaskResult> {
      this.calls.set("saturated", (this.calls.get("saturated") || 0) + 1);
      throw new CapacityWaitTimeout("Timed out waiting for shared reasoning capacity");
    }
  }
  const executor = new SaturatedExecutor();
  const config = loadConfig({ root, orchestrationMaxTasks: 4, orchestrationMaxParallel: 1, orchestrationMaxDepth: 2, orchestrationMaxAttempts: 1 });
  const orchestrator = new TaskOrchestrator(managerStub(), { config, executor });
  const started = await orchestrator.start({ repo_root: root, title: "saturated", tasks: [{ task_id: "saturated", kind: "analysis", title: "Saturated", objective: "saturated", max_attempts: 1 }] });
  const finished = await orchestrator.wait(String(started.workflow_id), 90);
  assert.equal(finished.state, "failed");
  assert.ok((executor.calls.get("saturated") || 0) <= 21, "capacity waits must be bounded");
  await orchestrator.shutdown();
});

test("orchestrator exposes raised default workflow limits and runs higher parallelism", async () => {
  const envKeys = [
    "AGY_CONTROL_GLOBAL_CONCURRENCY",
    "AGY_CONTROL_MAX_WORKFLOW_TASKS",
    "AGY_CONTROL_MAX_WORKFLOW_PARALLEL",
    "AGY_CONTROL_MAX_WORKFLOW_DEPTH"
  ] as const;
  const previous = Object.fromEntries(envKeys.map((key) => [key, process.env[key]]));
  for (const key of envKeys) delete process.env[key];
  const root = await fs.mkdtemp(path.join(os.tmpdir(), "agy-orchestrator-limits-"));
  const executor = new FakeExecutor();
  let orchestrator: TaskOrchestrator | undefined;
  try {
    const config = loadConfig({ root });
    orchestrator = new TaskOrchestrator(managerStub(), { config, executor });
    const capabilities = orchestrator.capabilities() as {
      task_graph: { max_tasks: number; max_depth: number };
      scheduling: { max_parallel: number; configured_global: number };
    };
    assert.equal(capabilities.task_graph.max_tasks, 128);
    assert.equal(capabilities.task_graph.max_depth, 8);
    assert.equal(capabilities.scheduling.max_parallel, 16);
    assert.equal(capabilities.scheduling.configured_global, 12);
    const tasks = Array.from({ length: 8 }, (_, index) => ({ task_id: `t${index}`, kind: "analysis" as const, title: `T${index}`, objective: `task ${index}` }));
    const started = await orchestrator.start({ repo_root: root, title: "wide graph", tasks });
    const finished = await orchestrator.wait(String(started.workflow_id), 10);
    assert.equal(finished.state, "succeeded");
    assert.ok(executor.peak >= 5, `expected higher parallel peak, got ${executor.peak}`);
  } finally {
    if (orchestrator) await orchestrator.shutdown();
    await fs.rm(root, { recursive: true, force: true });
    for (const key of envKeys) {
      const value = previous[key];
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
  }
});

test("TaskOrchestrator read-only workers follow per-client model routing and fallbacks and stop when unavailable", async () => {
  const sharedCatalog = [
    "aistudio--gemini-4-neon-high",
    "aistudio--gemini-4-hydrogen-high",
    "aistudio--claude-opus-9-0-high",
    "gemini-4-neon-xhigh",
    "gemini-4-hydrogen-xhigh",
    "claude-opus-5-5-high",
    "claude-opus-6-0-high",
    "claude-opus-4-6-thinking",
    "claude-sonnet-4-6",
  ];

  function modelOf(job: RunnerJob): string {
    const index = job.args.indexOf("--model");
    return index >= 0 ? job.args[index + 1] : "";
  }

  function createReadOnlyRunner(failCount: number): AgyRunnerLike & { models: string[] } {
    return {
      models: [] as string[],
      registerProcess(): void {},
      async kill(): Promise<void> {},
      async run(job: RunnerJob): Promise<AgyOutcome> {
        const model = modelOf(job);
        this.models.push(model);
        if (this.models.length <= failCount) {
          return { state: "failed", failureReason: "quota_exhausted", errorMessage: `quota exhausted on ${model}`, exitCode: 1, usage: { total_tokens: 1 } };
        }
        return {
          state: "done",
          exitCode: 0,
          usage: { input_tokens: 10, output_tokens: 5, total_tokens: 15 },
          structuredOutput: { status: "done", summary: `ok via ${model}`, confidence: 0.9, recommended_next_steps: [] },
        };
      },
    };
  }

  const cases: Array<{ client: string; tier: "fast" | "reasoning" | "expert"; expectedFallbackChain: string[] }> = [
    { client: "claude", tier: "expert", expectedFallbackChain: ["gemini-4-neon-xhigh", "gemini-4-hydrogen-xhigh"] },
    { client: "hermes", tier: "fast", expectedFallbackChain: ["claude-opus-6-0-high", "claude-opus-4-6-thinking"] },
    { client: "codex", tier: "reasoning", expectedFallbackChain: ["claude-opus-5-5-high", "claude-opus-4-6-thinking"] },
  ];

  for (const scenario of cases) {
    const root = await fs.mkdtemp(path.join(os.tmpdir(), `agy-orch-${scenario.client}-`));
    const runner = createReadOnlyRunner(1);
    const config = loadConfig({ client: scenario.client, root, live: true, modelIds: sharedCatalog, concurrency: { fast: 1, reasoning: 1, expert: 1 }, globalConcurrency: 1 });
    const orchestrator = new TaskOrchestrator(managerStub(), { config, runner });
    try {
      const capabilities = orchestrator.capabilities() as any;
      assert.equal(capabilities.worker.model_policy.version, "model-routing-v11");
      assert.equal(capabilities.worker.model_policy.client, scenario.client);
      assert.deepEqual(capabilities.worker.model_policy.tiers[scenario.tier], scenario.expectedFallbackChain);

      const started = await orchestrator.start({
        repo_root: root,
        title: `${scenario.client} fallback`,
        tasks: [{ task_id: "t1", kind: "analysis", title: "Inspect", objective: "Inspect module", tier: scenario.tier }],
      });
      const finished = await orchestrator.wait(String(started.workflow_id), 10);
      assert.equal(finished.state, "succeeded");
      assert.deepEqual(runner.models, scenario.expectedFallbackChain);
      assert.ok(!runner.models.some((model) => /aistudio--|sonnet/i.test(model)));
      const report = await orchestrator.report(String(started.workflow_id)) as any;
      assert.equal(report.task_results.t1.result.selected_model, scenario.expectedFallbackChain[1]);
      assert.deepEqual(report.task_results.t1.result.model_attempts.map((a: any) => a.model), scenario.expectedFallbackChain);
    } finally {
      await orchestrator.shutdown();
      await fs.rm(root, { recursive: true, force: true });
    }
  }

  // Unavailable allowed models stop immediately without retrying or touching disallowed/aistudio-- models
  const unavailableRoot = await fs.mkdtemp(path.join(os.tmpdir(), "agy-orch-unavailable-"));
  const unavailableRunner = createReadOnlyRunner(0);
  const unavailableConfig = loadConfig({
    client: "hermes",
    root: unavailableRoot,
    live: true,
    modelIds: ["aistudio--claude-opus-9-0-high", "claude-sonnet-4-6", "gemini-4-neon-xhigh"],
    concurrency: { fast: 1, reasoning: 1, expert: 1 },
    globalConcurrency: 1,
  });
  const unavailableOrchestrator = new TaskOrchestrator(managerStub(), { config: unavailableConfig, runner: unavailableRunner });
  try {
    const started = await unavailableOrchestrator.start({
      repo_root: unavailableRoot,
      title: "hermes unavailable",
      tasks: [{ task_id: "t1", kind: "research", title: "Research", objective: "Check files", max_attempts: 3 }],
    });
    const finished = await unavailableOrchestrator.wait(String(started.workflow_id), 10) as any;
    assert.equal(finished.state, "failed");
    assert.equal(unavailableRunner.models.length, 0);
    assert.equal(finished.tasks[0].attempts, 1);
    assert.match(String(finished.tasks[0].last_error || ""), /No policy-approved model is available for client hermes/);
  } finally {
    await unavailableOrchestrator.shutdown();
    await fs.rm(unavailableRoot, { recursive: true, force: true });
  }
});
