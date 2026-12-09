import { execFileSync, spawn } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendDir = path.resolve(__dirname, "..");
const backendDir = path.resolve(frontendDir, "..", "backend");
const mode = process.argv[2] === "start" ? "start" : "dev";
const extraArgs = process.argv.slice(3);

const venvPython =
  process.platform === "win32"
    ? path.join(backendDir, ".venv", "Scripts", "python.exe")
    : path.join(backendDir, ".venv", "bin", "python");

const nextBin = path.join(frontendDir, "node_modules", "next", "dist", "bin", "next");

function isPortListening(port, host = "127.0.0.1") {
  return new Promise((resolve) => {
    const socket = net.createConnection({ port, host });
    const done = (result) => {
      socket.destroy();
      resolve(result);
    };
    socket.setTimeout(500);
    socket.once("connect", () => done(true));
    socket.once("timeout", () => done(false));
    socket.once("error", () => done(false));
  });
}

function killProcessTree(child) {
  if (!child || child.exitCode !== null || !child.pid) return;
  try {
    if (process.platform === "win32") {
      execFileSync("taskkill", ["/PID", String(child.pid), "/T", "/F"], {
        stdio: "ignore",
      });
    } else {
      child.kill("SIGTERM");
    }
  } catch {
    // Process already exited
  }
}

async function main() {
  let backendChild = null;
  let nextChild = null;
  let shuttingDown = false;

  const shutdown = (exitCode = 0) => {
    if (shuttingDown) return;
    shuttingDown = true;
    killProcessTree(backendChild);
    killProcessTree(nextChild);
    process.exit(exitCode);
  };

  process.on("SIGINT", () => shutdown(0));
  process.on("SIGTERM", () => shutdown(0));
  process.on("exit", () => {
    killProcessTree(backendChild);
    killProcessTree(nextChild);
  });

  if (fs.existsSync(venvPython)) {
    const alreadyUp = await isPortListening(8000);
    if (alreadyUp) {
      console.log("[dev] FastAPI backend already listening on http://127.0.0.1:8000");
    } else {
      console.log("[dev] Starting FastAPI backend on http://127.0.0.1:8000...");
      const uvicornArgs = [
        "-m",
        "uvicorn",
        "main:app",
        "--app-dir",
        backendDir,
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
      ];
      if (mode === "dev") {
        uvicornArgs.push("--reload");
      }
      backendChild = spawn(venvPython, uvicornArgs, {
        cwd: backendDir,
        stdio: "inherit",
      });
      backendChild.on("exit", (code) => {
        if (!shuttingDown && code && code !== 0) {
          console.error(`[dev] Backend exited with code ${code}`);
        }
      });
    }
  } else {
    console.log("[dev] No local backend/.venv found; running Next.js only.");
  }

  nextChild = spawn(process.execPath, [nextBin, mode, ...extraArgs], {
    cwd: frontendDir,
    stdio: "inherit",
  });

  nextChild.on("exit", (code) => {
    shutdown(code ?? 0);
  });
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
