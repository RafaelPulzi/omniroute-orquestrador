// Inicializador do servidor MCP (stdio) do OmniRoute para o app Claude Desktop, Cursor ou outro cliente MCP.
//
// Normalmente basta `omniroute --mcp`. Este arquivo existe por causa de um problema visto no OmniRoute 3.8.x:
// o server.js só liga o MCP se import.meta.url terminar com process.argv[1]. Em pastas com acento
// (ex.: C:\Users\João), a URL vem codificada (Jo%C3%A3o), a comparação falha e o processo sai
// sem erro ("Server disconnected"). Aqui o servidor é chamado direto.
//
// Pasta do pacote: variável OMNIROUTE_PKG, senão `npm root -g`/omniroute, senão %APPDATA%\npm\node_modules\omniroute.
import { execSync } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

function acharPacote() {
  if (process.env.OMNIROUTE_PKG && existsSync(process.env.OMNIROUTE_PKG)) return process.env.OMNIROUTE_PKG;
  try {
    const raiz = execSync("npm root -g", { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
    if (existsSync(join(raiz, "omniroute"))) return join(raiz, "omniroute");
  } catch { /* npm indisponível */ }
  const appdata = process.env.APPDATA || join(homedir(), "AppData", "Roaming");
  return join(appdata, "npm", "node_modules", "omniroute");
}

const ROOT = acharPacote();

// 1) Toda saída de log vai para stderr: stdout é só do protocolo MCP.
await import(pathToFileURL(join(ROOT, "bin", "mcpStdioConsoleGuard.mjs")).href);

// 2) Mesmo ambiente do comando `omniroute --mcp`.
try { process.loadEnvFile(join(ROOT, ".env")); } catch { /* sem .env */ }
process.chdir(ROOT);

// 3) Liga o servidor.
const server = await import(pathToFileURL(join(ROOT, "dist", "open-sse", "mcp-server", "server.js")).href);
await server.startMcpStdio();
