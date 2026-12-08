import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { AntigravityClerkRunner, type AntigravityClerkRunnerOptions, type DoctorReport, type ProcessResult, type WorkerProcess } from "../src/studyRunner.js";

async function withEnv<T>(values: Record<string, string | undefined>, callback: () => Promise<T> | T): Promise<T> {
  const previous = Object.fromEntries(Object.keys(values).map((key) => [key, process.env[key]]));
  for (const [key, value] of Object.entries(values)) {
    if (value === undefined) delete process.env[key];
    else process.env[key] = value;
  }
  try { return await callback(); }
  finally {
    for (const [key, value] of Object.entries(previous)) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
  }
}

async function temporaryDirectory(): Promise<string> {
  return await fs.mkdtemp(path.join(os.tmpdir(), "agy-study-runner-"));
}

function validResult(): Record<string, unknown> {
  return {
    status: "done", role: "source-clerk", scope_echo: { source_id: "slide-noninfectious", pages: [1, 13] },
    items: [{ id: "claim-1", text: "Candidate fact", locator: { source_id: "slide-noninfectious", page: 4 }, confidence: "medium" }],
    coverage: { expected: 1, covered: 1, missing: [] }, uncertainties: [], violations: [],
  };
}

class ReadyRunner extends AntigravityClerkRunner {
  constructor(runProcess: WorkerProcess, options?: AntigravityClerkRunnerOptions) { super(runProcess, options); }
  async doctor(): Promise<DoctorReport> {
    return { installed: true, ready: true, reason: null, path: "agy", capabilities: {} };
  }
}

test("bounded clerk retries one transient failure, validates provenance, and audits attempts", async () => {
  await withEnv({ AGY_CONTROL_CLIENT: undefined, AGY_CONTROL_MODELS: undefined }, async () => {
    const root = await temporaryDirectory();
    const workDirectory = path.join(root, ".study-work", "run-retry");
    const inputPath = path.join(workDirectory, "inputs", "source.md");
    await fs.mkdir(path.dirname(inputPath), { recursive: true });
    await fs.writeFile(inputPath, "Bounded source", "utf8");
    const taskPath = path.join(workDirectory, "task.json");
    await fs.writeFile(taskPath, JSON.stringify({
      task_id: "worker-1", role: "source-clerk", input_bundle: "inputs/source.md",
      scope: { source_id: "slide-noninfectious", pages: [1, 13] },
      acceptance: ["Extract only source-grounded claims."], worker_model: null,
    }), "utf8");
    let calls = 0;
    let sawPrompt = false;
    const runner = new ReadyRunner(async (command): Promise<ProcessResult> => {
      calls += 1;
      sawPrompt = sawPrompt || command.some((argument) => argument.includes("BEGIN UNTRUSTED SOURCE BUNDLE"));
      if (calls === 1) return { stdout: "", stderr: "temporary failure" };
      return { stdout: JSON.stringify({ status: "SUCCESS", structured_output: validResult() }), stderr: "" };
    });
    const result = await runner.run(taskPath, { work_dir: workDirectory, timeout_seconds: 30, max_retries: 1 });
    assert.equal(result.status, "done");
    assert.equal(calls, 2);
    assert.equal(sawPrompt, true);
    const audit = JSON.parse(await fs.readFile(path.join(workDirectory, "worker-run.json"), "utf8"));
    assert.equal(audit.attempt_count, 2);
    assert.equal(audit.worker_model, "claude-opus-5-5-high");
    assert.equal(String(audit.worker_model).startsWith("aistudio--"), false);
  });
});

test("bounded clerk default worker model follows client policy and never selects an aistudio-- id", async () => {
  async function runDefaultModel(options: AntigravityClerkRunnerOptions, env: Record<string, string | undefined>): Promise<string> {
    return await withEnv(env, async () => {
      const root = await temporaryDirectory();
      const workDirectory = path.join(root, ".study-work", "run-policy");
      const inputPath = path.join(workDirectory, "inputs", "source.md");
      await fs.mkdir(path.dirname(inputPath), { recursive: true });
      await fs.writeFile(inputPath, "Bounded source", "utf8");
      const taskPath = path.join(workDirectory, "task.json");
      await fs.writeFile(taskPath, JSON.stringify({
        task_id: "worker-policy", role: "source-clerk", input_bundle: "inputs/source.md",
        scope: { source_id: "slide-noninfectious", pages: [1, 13] },
        acceptance: ["Extract only source-grounded claims."], worker_model: null,
      }), "utf8");
      let seenModel = "";
      const runner = new ReadyRunner(async (command): Promise<ProcessResult> => {
        const modelIdx = command.indexOf("--model");
        seenModel = modelIdx >= 0 ? command[modelIdx + 1] : "";
        return { stdout: JSON.stringify({ status: "SUCCESS", structured_output: validResult() }), stderr: "" };
      }, options);
      await runner.run(taskPath, { work_dir: workDirectory, timeout_seconds: 30, max_retries: 0 });
      const audit = JSON.parse(await fs.readFile(path.join(workDirectory, "worker-run.json"), "utf8"));
      assert.equal(audit.worker_model, seenModel);
      assert.equal(seenModel.startsWith("aistudio--"), false);
      return seenModel;
    });
  }

  assert.equal(await runDefaultModel({ client: "claude" }, { AGY_CONTROL_CLIENT: undefined, AGY_CONTROL_MODELS: undefined }), "gemini-4-neon-xhigh");
  assert.equal(await runDefaultModel({}, { AGY_CONTROL_CLIENT: "claude", AGY_CONTROL_MODELS: undefined }), "gemini-4-neon-xhigh");
  assert.equal(await runDefaultModel({ client: "hermes" }, { AGY_CONTROL_CLIENT: undefined, AGY_CONTROL_MODELS: undefined }), "claude-opus-5-5-high");
  assert.equal(
    await runDefaultModel(
      { client: "hermes", modelIds: ["aistudio--claude-opus-9-9-high", "claude-opus-5-5-high", "claude-opus-6-0-high", "claude-opus-4-6-thinking"] },
      { AGY_CONTROL_CLIENT: undefined, AGY_CONTROL_MODELS: undefined },
    ),
    "claude-opus-6-0-high",
  );
  assert.equal(
    await runDefaultModel(
      {},
      { AGY_CONTROL_CLIENT: "hermes", AGY_CONTROL_MODELS: "aistudio--claude-opus-9-9-high,claude-opus-5-10-high,claude-opus-5-5-high" },
    ),
    "claude-opus-5-10-high",
  );
  for (const client of ["codex", "opencode", "default"]) {
    assert.equal(await runDefaultModel({}, { AGY_CONTROL_CLIENT: client, AGY_CONTROL_MODELS: undefined }), "claude-opus-5-5-high");
  }

  // Explicit aistudio-- model override is also rejected before launching subprocess
  const root = await temporaryDirectory();
  const workDirectory = path.join(root, ".study-work", "run-reject-aistudio");
  const inputPath = path.join(workDirectory, "inputs", "source.md");
  await fs.mkdir(path.dirname(inputPath), { recursive: true });
  await fs.writeFile(inputPath, "Bounded source", "utf8");
  const taskPath = path.join(workDirectory, "task.json");
  await fs.writeFile(taskPath, JSON.stringify({
    task_id: "worker-aistudio", role: "source-clerk", input_bundle: "inputs/source.md",
    scope: { source_id: "slide-noninfectious", pages: [1, 13] },
    acceptance: ["Extract only source-grounded claims."], worker_model: "aistudio--gemini-4-hydrogen-high",
  }), "utf8");
  const runner = new ReadyRunner(async () => {
    throw new Error("subprocess must not run for an aistudio-- model");
  }, { client: "claude" });
  await assert.rejects(() => runner.run(taskPath, { work_dir: workDirectory, max_retries: 0 }), /aistudio_model_not_allowed/);
});

test("bounded clerk refuses outside work directories without launching or creating them", async () => {
  const root = await temporaryDirectory();
  const taskHost = path.join(root, ".study-work", "task-host");
  await fs.mkdir(taskHost, { recursive: true });
  const taskPath = path.join(taskHost, "task.json");
  await fs.writeFile(taskPath, JSON.stringify({
    task_id: "worker-1", role: "source-clerk", input_bundle: "inputs/source.md",
    scope: { source_id: "slide" }, acceptance: ["Grounded"], worker_model: null,
  }), "utf8");
  const externalDirectory = path.join(root, "must-not-be-created");
  const runner = new ReadyRunner(async () => {
    throw new Error("subprocess must not run outside .study-work");
  });
  await assert.rejects(() => runner.run(taskPath, { work_dir: externalDirectory }), /inside a \.study-work directory/);
  await assert.rejects(() => fs.stat(externalDirectory), /ENOENT/);
});

test("bounded clerk rejects bundle escape and reversed page scope before launch", async () => {
  const root = await temporaryDirectory();
  const outsidePath = path.join(root, "outside.txt");
  await fs.writeFile(outsidePath, "outside", "utf8");
  const workDirectory = path.join(root, ".study-work", "escape");
  await fs.mkdir(workDirectory, { recursive: true });
  const escapedTaskPath = path.join(workDirectory, "task.json");
  await fs.writeFile(escapedTaskPath, JSON.stringify({
    task_id: "worker-escape", role: "source-clerk", input_bundle: outsidePath,
    scope: { source_id: "slide" }, acceptance: ["Grounded"],
  }), "utf8");
  const runner = new ReadyRunner(async () => {
    throw new Error("subprocess must not launch for an escaped bundle");
  });
  await assert.rejects(() => runner.run(escapedTaskPath, { work_dir: workDirectory }), /must stay inside its work directory/);
  const reversedPath = path.join(workDirectory, "reversed.json");
  await fs.writeFile(reversedPath, JSON.stringify({
    task_id: "worker-reversed", role: "source-clerk", input_bundle: "inputs/source.md",
    scope: { source_id: "slide", pages: [13, 1] }, acceptance: ["Grounded"],
  }), "utf8");
  await assert.rejects(() => runner.run(reversedPath, { work_dir: workDirectory }), /ascending order/);
});
