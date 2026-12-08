import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { clientName, loadConfig } from "../src/config.js";

async function withEnv(values: Record<string, string | undefined>, run: () => Promise<void> | void): Promise<void> {
  const previous = Object.fromEntries(Object.keys(values).map((name) => [name, process.env[name]]));
  for (const [name, value] of Object.entries(values)) {
    if (value === undefined) delete process.env[name];
    else process.env[name] = value;
  }
  try {
    await run();
  } finally {
    for (const [name, value] of Object.entries(previous)) {
      if (value === undefined) delete process.env[name];
      else process.env[name] = value;
    }
  }
}

test("each MCP client gets its own persisted-state root while sharing the AGY capacity locks", async () => {
  await withEnv({ AGY_CONTROL_CLIENT: "claude", AGY_CONTROL_ROOT: undefined, AGY_CONTROL_LOCK_ROOT: undefined, XDG_STATE_HOME: "/state" }, () => {
    const claude = loadConfig();
    assert.equal(claude.client, "claude");
    assert.equal(claude.root, path.join("/state", "agy-control-mcp-claude"));
    assert.equal(claude.lockRoot, path.join("/state", "agy-control-mcp", "locks"));
  });
  await withEnv({ AGY_CONTROL_CLIENT: "codex", AGY_CONTROL_ROOT: undefined, AGY_CONTROL_LOCK_ROOT: undefined, XDG_STATE_HOME: "/state" }, () => {
    assert.equal(loadConfig().root, path.join("/state", "agy-control-mcp"), "codex keeps the original root that holds its existing state");
    assert.equal(loadConfig().lockRoot, path.join("/state", "agy-control-mcp", "locks"));
  });
  await withEnv({ AGY_CONTROL_CLIENT: undefined, AGY_CONTROL_ROOT: undefined, AGY_CONTROL_LOCK_ROOT: undefined, XDG_STATE_HOME: "/state" }, () => {
    assert.equal(loadConfig().client, "default");
    assert.equal(loadConfig().root, path.join("/state", "agy-control-mcp"));
  });
});

test("an explicit root keeps its own lock directory so isolated runs never contend with the live backend", () => {
  const config = loadConfig({ root: "/tmp/isolated-root" });
  assert.equal(config.lockRoot, path.join("/tmp/isolated-root", "locks"));
});

test("client names are normalised and unsafe values fall back to the default root", () => {
  assert.equal(clientName(" OpenCode "), "opencode");
  assert.equal(clientName("../escape"), "default");
  assert.equal(clientName("a/b"), "default");
  assert.equal(clientName(""), "default");
});

test("the server instructions are client-neutral and do not name a single host", async () => {
  const source = await fs.readFile(path.resolve("src", "server.ts"), "utf8");
  assert.doesNotMatch(source, /this Codex session|so Codex can route|Codex remains/);
  assert.match(source, /commander session/);
});

test("the launcher resolves its repository from its own location and answers MCP initialize", { skip: process.platform === "win32" }, async () => {
  const launcher = path.resolve("scripts", "agy-control-mcp");
  const mode = (await fs.stat(launcher)).mode;
  assert.ok(mode & 0o100, "launcher must be executable");
  const script = await fs.readFile(launcher, "utf8");
  assert.doesNotMatch(script, /\/home\/aesc/);
  assert.match(script, /dist\/index\.js|"\$server"/);
  assert.match(script, /--client/);
  const child = spawn(launcher, ["--client", "contract-test"], { env: { ...process.env, AGY_CONTROL_ROOT: path.resolve("dist-test", "launcher-root") }, stdio: ["pipe", "pipe", "pipe"] });
  let stdout = "";
  child.stdout.on("data", (chunk: Buffer) => { stdout += chunk.toString("utf8"); });
  child.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "contract", version: "1" } } })}\n`);
  const deadline = Date.now() + 20_000;
  while (!stdout.includes("\n") && Date.now() < deadline) await new Promise((resolve) => setTimeout(resolve, 50));
  child.kill();
  assert.match(stdout, /"serverInfo"/);
});

test("the launcher sets 600s silent-response timeouts and propagates them to the agy wrapper", { skip: process.platform === "win32", timeout: 30_000 }, async () => {
  const launcher = path.resolve("scripts", "agy-control-mcp");
  const script = await fs.readFile(launcher, "utf8");
  assert.match(script, /AGY_CONTROL_IDLE_TIMEOUT="\$\{AGY_CONTROL_IDLE_TIMEOUT:-600\}"/);
  assert.match(script, /AGY_RESPONSE_TIMEOUT="\$\{AGY_RESPONSE_TIMEOUT:-\$AGY_CONTROL_IDLE_TIMEOUT\}"/);

  const tempRoot = await fs.mkdtemp(path.join(os.tmpdir(), "agy-launcher-env-"));
  const repoDir = path.join(tempRoot, "repo");
  const controlRoot = path.join(tempRoot, "control");
  const lockRoot = path.join(tempRoot, "locks");
  const fakeAgy = path.join(tempRoot, "fake-agy");
  await fs.mkdir(repoDir, { recursive: true });
  await fs.writeFile(path.join(repoDir, "sample.txt"), "hello\n", "utf8");
  await fs.writeFile(fakeAgy, [
    `#!${process.execPath}`,
    "const args = process.argv.slice(2);",
    "if (args[0] === 'models') { process.stdout.write('gemini-4-neon-xhigh\\tNeon XHigh\\ngemini-4-hydrogen-xhigh\\tHydrogen XHigh\\n'); process.exit(0); }",
    "if (args[0] === '--version') { process.stdout.write('agy 0.0.0-test\\n'); process.exit(0); }",
    "const modelIdx = args.indexOf('--model');",
    "const model = modelIdx >= 0 ? args[modelIdx + 1] : '';",
    "process.stdin.resume();",
    "process.stdin.on('end', () => {",
    "  process.stdout.write(JSON.stringify({ event: 'init', init: { conversation_id: 'conv-1', model } }) + '\\n');",
    "  process.stdout.write(JSON.stringify({ event: 'result', result: { conversation_id: 'conv-1', status: 'SUCCESS', usage: { input_tokens: 1, output_tokens: 1, total_tokens: 2 }, structured_output: {",
    "    status: 'done', summary: 'env verified', confidence: 1, recommended_next_steps: [],",
    "    artifacts: [{",
    "      model,",
    "      AGY_RESPONSE_TIMEOUT: process.env.AGY_RESPONSE_TIMEOUT || null,",
    "      AGY_CONTROL_IDLE_TIMEOUT: process.env.AGY_CONTROL_IDLE_TIMEOUT || null,",
    "      AGY_CONTROL_CLIENT: process.env.AGY_CONTROL_CLIENT || null,",
    "      AGY_CONTROL_NO_CASCADE: process.env.AGY_CONTROL_NO_CASCADE || null",
    "    }]",
    "  } } }) + '\\n');",
    "});",
  ].join("\n"), { mode: 0o700 });

  const childEnv: NodeJS.ProcessEnv = { ...process.env };
  delete childEnv.AGY_CONTROL_IDLE_TIMEOUT;
  delete childEnv.AGY_RESPONSE_TIMEOUT;
  delete childEnv.AGY_CONTROL_CLIENT;
  childEnv.AGY_BIN = fakeAgy;
  childEnv.AGY_CONTROL_ROOT = controlRoot;
  childEnv.AGY_CONTROL_LOCK_ROOT = lockRoot;

  const child = spawn(launcher, ["--client", "claude"], { env: childEnv, stdio: ["pipe", "pipe", "pipe"] });
  const responses = new Map<number, any>();
  let stdoutBuf = "";
  let stderrBuf = "";
  child.stdout.on("data", (chunk: Buffer) => {
    stdoutBuf += chunk.toString("utf8");
    let nl: number;
    while ((nl = stdoutBuf.indexOf("\n")) >= 0) {
      const line = stdoutBuf.slice(0, nl).trim();
      stdoutBuf = stdoutBuf.slice(nl + 1);
      if (!line) continue;
      const parsed = JSON.parse(line);
      if (typeof parsed.id === "number") responses.set(parsed.id, parsed);
    }
  });
  child.stderr.on("data", (chunk: Buffer) => { stderrBuf += chunk.toString("utf8"); });

  const send = (payload: Record<string, unknown>) => {
    child.stdin.write(`${JSON.stringify(payload)}\n`);
  };
  const waitForId = async (id: number, timeoutMs = 15_000): Promise<any> => {
    const deadline = Date.now() + timeoutMs;
    while (!responses.has(id) && Date.now() < deadline) await new Promise((resolve) => setTimeout(resolve, 25));
    assert.ok(responses.has(id), `timed out waiting for JSON-RPC id=${id}; stderr=${stderrBuf}`);
    return responses.get(id);
  };

  try {
    send({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "launcher-test", version: "1" } } });
    await waitForId(1);
    send({ jsonrpc: "2.0", method: "notifications/initialized", params: {} });

    send({
      jsonrpc: "2.0", id: 2, method: "tools/call",
      params: {
        name: "agy_workflow_start",
        arguments: {
          repo_root: repoDir,
          title: "Verify launcher wrapper env",
          tasks: [{ task_id: "check-env", kind: "analysis", title: "Check env", objective: "Inspect sample.txt", allowed_paths: ["sample.txt"] }],
        },
      },
    });
    const started = (await waitForId(2)).result.structuredContent;
    assert.ok(started.workflow_id);

    send({ jsonrpc: "2.0", id: 3, method: "tools/call", params: { name: "agy_workflow_wait", arguments: { workflow_id: started.workflow_id, timeout_seconds: 15 } } });
    const waited = (await waitForId(3)).result.structuredContent;
    assert.equal(waited.state, "succeeded");

    send({ jsonrpc: "2.0", id: 4, method: "tools/call", params: { name: "agy_workflow_report", arguments: { workflow_id: started.workflow_id } } });
    const report = (await waitForId(4)).result.structuredContent;
    const taskResult = report.task_results["check-env"].result;
    assert.equal(taskResult.status, "succeeded");
    assert.equal(taskResult.selected_model, "gemini-4-neon-xhigh");
    assert.deepEqual(taskResult.artifacts[0], {
      model: "gemini-4-neon-xhigh",
      AGY_RESPONSE_TIMEOUT: "600",
      AGY_CONTROL_IDLE_TIMEOUT: "600",
      AGY_CONTROL_CLIENT: "claude",
      AGY_CONTROL_NO_CASCADE: "1",
    });
  } finally {
    child.kill();
    await fs.rm(tempRoot, { recursive: true, force: true });
  }
});
