import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PID_FILE = path.resolve(__dirname, '../../test-results/.e2e-pids.json');

function killTree(pid: number | undefined): void {
  if (!pid || !Number.isInteger(pid) || pid <= 0) return;
  try {
    execFileSync('taskkill', ['/PID', String(pid), '/T', '/F'], {
      stdio: 'ignore',
      windowsHide: true,
    });
  } catch {
    // Process may already have exited.
  }
}

export default async function globalTeardown() {
  if (!fs.existsSync(PID_FILE)) return;
  try {
    const raw = JSON.parse(fs.readFileSync(PID_FILE, 'utf-8')) as {
      backendPid?: number;
      frontendPid?: number;
    };
    killTree(raw.frontendPid);
    killTree(raw.backendPid);
  } finally {
    fs.rmSync(PID_FILE, { force: true });
  }
}
