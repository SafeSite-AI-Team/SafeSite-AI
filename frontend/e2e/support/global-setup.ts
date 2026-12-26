import { spawn, type ChildProcess } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { ensureE2EEnv } from './env';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const FRONTEND_DIR = path.resolve(__dirname, '../..');
const REPO_ROOT = path.resolve(FRONTEND_DIR, '..');
const PID_FILE = path.resolve(FRONTEND_DIR, 'test-results/.e2e-pids.json');

async function waitForUrl(url: string, timeoutMs = 30_000): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const resp = await fetch(url);
      if (resp.ok) return;
    } catch {
      // Server still booting
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`Timed out waiting for ${url}`);
}

function spawnDetached(command: string, args: string[], cwd: string, env: NodeJS.ProcessEnv): ChildProcess {
  const child = spawn(command, args, {
    cwd,
    env,
    stdio: 'ignore',
    windowsHide: true,
    detached: false,
  });
  child.unref();
  return child;
}

export default async function globalSetup() {
  const env = ensureE2EEnv();
  const backendPython = path.resolve(REPO_ROOT, 'backend/.venv/Scripts/python.exe');
  const backendScript = path.resolve(__dirname, 'e2e_backend.py');
  const viteBin = path.resolve(FRONTEND_DIR, 'node_modules/vite/bin/vite.js');
  const backendPort = process.env.E2E_BACKEND_PORT!;
  const frontendPort = process.env.E2E_FRONTEND_PORT!;

  const backend = spawnDetached(
    backendPython,
    [backendScript],
    REPO_ROOT,
    {
      ...process.env,
      E2E_ADMIN_EMAIL: env.adminEmail,
      E2E_ADMIN_PASSWORD: env.adminPassword,
      E2E_SUP_EMAIL: env.supervisorEmail,
      E2E_SUP_PASSWORD: env.supervisorPassword,
      E2E_BACKEND_PORT: backendPort,
    },
  );

  const frontend = spawnDetached(
    process.execPath,
    [viteBin, '--host', '127.0.0.1', '--port', frontendPort, '--strictPort'],
    FRONTEND_DIR,
    {
      ...process.env,
      VITE_API_BASE_URL: `${env.backendUrl}/api/v1`,
    },
  );

  fs.mkdirSync(path.dirname(PID_FILE), { recursive: true });
  fs.writeFileSync(
    PID_FILE,
    JSON.stringify({ backendPid: backend.pid, frontendPid: frontend.pid }),
  );

  await Promise.all([
    waitForUrl(`${env.backendUrl}/api/v1/health`),
    waitForUrl(`${env.frontendUrl}/login`),
  ]);
}
