import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { AgyRunner, agyEnvironment, DEFAULT_IDLE_TIMEOUT_SECONDS, resolveIdleTimeoutSeconds } from "../src/runner.js";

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

async function withLogs<T>(callback: (directory: string) => Promise<T>): Promise<T> {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), "agy-runner-test-"));
  try { return await callback(directory); }
  finally { await fs.rm(directory, { recursive: true, force: true }); }
}

test("runner reconstructs an NDJSON result split across stdout chunks", async () => {
  await withLogs(async (directory) => {
    const event = JSON.stringify({ event: "result", result: { status: "SUCCESS", structured_output: { patch: "diff --git a/a b/a", summary: "ok", confidence: 1, changed_files: [], recommended_action: "ready_for_review" }, usage: { total_tokens: 1 } } }) + "\n";
    const script = `const text=${JSON.stringify(event)};process.stdout.write(text.slice(0,19));setTimeout(()=>process.stdout.write(text.slice(19)),30);`;
    const outcome = await new AgyRunner().run({ runId: "fragmented", command: process.execPath, args: ["-e", script], cwd: process.cwd(), prompt: "ignored", eventLogPath: path.join(directory, "events.ndjson"), stderrLogPath: path.join(directory, "stderr.log"), timeoutSeconds: 5, tokenBudget: 100, maxLogBytes: 4096 });
    assert.equal(outcome.state, "done");
    assert.equal((outcome.structuredOutput as any).summary, "ok");
    const eventLog = await fs.readFile(path.join(directory, "events.ndjson"), "utf8");
    assert.equal(eventLog.includes("diff --git"), false);
    assert.match(eventLog, /patch omitted/);
  });
});

test("runner kills the process tree immediately when the token budget is exceeded", async () => {
  await withLogs(async (directory) => {
    const event = JSON.stringify({ event: "step_update", step_update: { step_index: 1, usage: { output_tokens: 100 } } });
    const survivedPath = path.join(directory, "survived-natural-timeout");
    const script = `const fs=require('fs');console.log(${JSON.stringify(event)});setTimeout(()=>{fs.writeFileSync(${JSON.stringify(survivedPath)},'survived');process.exit(0)},5000);`;
    const outcome = await new AgyRunner().run({ runId: "budget", command: process.execPath, args: ["-e", script], cwd: process.cwd(), prompt: "ignored", eventLogPath: path.join(directory, "events.ndjson"), stderrLogPath: path.join(directory, "stderr.log"), timeoutSeconds: 10, tokenBudget: 10, maxLogBytes: 4096 });
    assert.equal(outcome.failureReason, "budget_exceeded");
    await assert.rejects(() => fs.access(survivedPath), /ENOENT/);
  });
});

test("runner enforces follow-up budgets using cumulative usage deltas", async () => {
  await withLogs(async (directory) => {
    const cumulative = { input_tokens: 1200, output_tokens: 800, thinking_tokens: 700, cache_read_tokens: 600, total_tokens: 2700 };
    const event = JSON.stringify({ event: "result", result: { conversation_id: "conversation", status: "SUCCESS", structured_output: { patch: "diff", summary: "ok", confidence: 1, changed_files: [], recommended_action: "ready_for_review" }, usage: cumulative } }) + "\n";
    const script = `process.stdout.write(${JSON.stringify(event)});`;
    const outcome = await new AgyRunner().run({
      runId: "delta", command: process.execPath, args: ["-e", script], cwd: process.cwd(), prompt: "ignored",
      eventLogPath: path.join(directory, "events.ndjson"), stderrLogPath: path.join(directory, "stderr.log"), timeoutSeconds: 5, tokenBudget: 600, maxLogBytes: 4096,
      conversationId: "conversation", conversationUsageBaseline: { input_tokens: 1000, output_tokens: 500, thinking_tokens: 500, cache_read_tokens: 400, total_tokens: 2000 }
    });
    assert.equal(outcome.state, "done");
    assert.deepEqual(outcome.usage, { input_tokens: 200, output_tokens: 300, thinking_tokens: 200, cache_read_tokens: 200, total_tokens: 700 });
    assert.deepEqual(outcome.conversationUsage, cumulative);
  });
});

test("default silent-response limit is 600s and AGY_RESPONSE_TIMEOUT reaches the spawned agy wrapper", async () => {
  assert.equal(DEFAULT_IDLE_TIMEOUT_SECONDS, 600);
  assert.equal(resolveIdleTimeoutSeconds(900, {}), 600);
  assert.equal(resolveIdleTimeoutSeconds(300, {}), 300);
  assert.equal(resolveIdleTimeoutSeconds(900, { AGY_CONTROL_IDLE_TIMEOUT: "480" }), 480);

  assert.equal(agyEnvironment(600, {}).AGY_RESPONSE_TIMEOUT, "600");
  assert.equal(agyEnvironment(600, {}).AGY_CONTROL_NO_CASCADE, "1");
  assert.equal(agyEnvironment(480, { AGY_CONTROL_IDLE_TIMEOUT: "480" }).AGY_RESPONSE_TIMEOUT, "480");
  assert.equal(agyEnvironment(600, { AGY_RESPONSE_TIMEOUT: "720" }).AGY_RESPONSE_TIMEOUT, "720");
  assert.equal(agyEnvironment(600, { AGY_RESPONSE_TIMEOUT: "" }).AGY_RESPONSE_TIMEOUT, "600");

  await withEnv({ AGY_CONTROL_IDLE_TIMEOUT: undefined, AGY_RESPONSE_TIMEOUT: undefined }, async () => {
    await withLogs(async (directory) => {
      const script = [
        "const payload = { event: 'result', result: { status: 'SUCCESS', structured_output: {",
        "  agy_response_timeout: process.env.AGY_RESPONSE_TIMEOUT,",
        "  agy_control_no_cascade: process.env.AGY_CONTROL_NO_CASCADE",
        "}, usage: { total_tokens: 1 } } };",
        "process.stdout.write(JSON.stringify(payload) + '\\n');",
      ].join("");
      const outcome = await new AgyRunner().run({
        runId: "env-check", command: process.execPath, args: ["-e", script], cwd: process.cwd(), prompt: "ignored",
        eventLogPath: path.join(directory, "events.ndjson"), stderrLogPath: path.join(directory, "stderr.log"),
        timeoutSeconds: 30, tokenBudget: 100, maxLogBytes: 4096,
      });
      assert.equal(outcome.state, "done");
      assert.deepEqual(outcome.structuredOutput, { agy_response_timeout: "600", agy_control_no_cascade: "1" });
    });
  });
});

test("runner enforces silent idle timeout separately while preserving overall job timeout", { timeout: 20_000 }, async () => {
  // 1) Silent process exceeding configured idle timeout triggers unresponsive error before overall job timeout
  await withEnv({ AGY_CONTROL_IDLE_TIMEOUT: "1", AGY_RESPONSE_TIMEOUT: "1" }, async () => {
    await withLogs(async (directory) => {
      const outcome = await new AgyRunner().run({
        runId: "idle-timeout", command: process.execPath, args: ["-e", "setTimeout(() => {}, 10000);"], cwd: process.cwd(), prompt: "ignored",
        eventLogPath: path.join(directory, "events.ndjson"), stderrLogPath: path.join(directory, "stderr.log"),
        timeoutSeconds: 10, tokenBudget: 100, maxLogBytes: 4096,
      });
      assert.equal(outcome.state, "timeout");
      assert.equal(outcome.failureReason, "timeout");
      assert.equal(outcome.errorMessage, "AGY model unresponsive for 1s");
    });
  });

  // 2) Active process that keeps emitting output still hits the overall job timeout
  await withEnv({ AGY_CONTROL_IDLE_TIMEOUT: "1", AGY_RESPONSE_TIMEOUT: "1" }, async () => {
    await withLogs(async (directory) => {
      const script = "const t = setInterval(() => process.stderr.write('tick\\n'), 300); setTimeout(() => { clearInterval(t); }, 10000);";
      const outcome = await new AgyRunner().run({
        runId: "overall-timeout-active", command: process.execPath, args: ["-e", script], cwd: process.cwd(), prompt: "ignored",
        eventLogPath: path.join(directory, "events.ndjson"), stderrLogPath: path.join(directory, "stderr.log"),
        timeoutSeconds: 2, tokenBudget: 100, maxLogBytes: 4096,
      });
      assert.equal(outcome.state, "timeout");
      assert.equal(outcome.failureReason, "timeout");
      assert.equal(outcome.errorMessage, "AGY exceeded 2s");
    });
  });

  // 3) When idle limit >= job timeout (e.g. 600s idle vs 1s job timeout), overall job timeout wins cleanly
  await withEnv({ AGY_CONTROL_IDLE_TIMEOUT: "600", AGY_RESPONSE_TIMEOUT: "600" }, async () => {
    await withLogs(async (directory) => {
      const outcome = await new AgyRunner().run({
        runId: "overall-timeout-silent", command: process.execPath, args: ["-e", "setTimeout(() => {}, 10000);"], cwd: process.cwd(), prompt: "ignored",
        eventLogPath: path.join(directory, "events.ndjson"), stderrLogPath: path.join(directory, "stderr.log"),
        timeoutSeconds: 1, tokenBudget: 100, maxLogBytes: 4096,
      });
      assert.equal(outcome.state, "timeout");
      assert.equal(outcome.failureReason, "timeout");
      assert.equal(outcome.errorMessage, "AGY exceeded 1s");
    });
  });

  // 4) Wrapper exit 124 timeout is classified as timeout rather than interrupted
  await withLogs(async (directory) => {
    const script = "process.stderr.write('timeout: no response from model gemini-4-neon-xhigh (antigravity) for 600s\\n'); process.exit(124);";
    const outcome = await new AgyRunner().run({
      runId: "wrapper-timeout", command: process.execPath, args: ["-e", script], cwd: process.cwd(), prompt: "ignored",
      eventLogPath: path.join(directory, "events.ndjson"), stderrLogPath: path.join(directory, "stderr.log"),
      timeoutSeconds: 10, tokenBudget: 100, maxLogBytes: 4096,
    });
    assert.equal(outcome.state, "timeout");
    assert.equal(outcome.failureReason, "timeout");
    assert.match(outcome.errorMessage || "", /no response from model/i);
  });
});
