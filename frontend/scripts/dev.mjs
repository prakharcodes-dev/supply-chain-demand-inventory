import {spawn} from 'node:child_process'
import {existsSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import path from 'node:path'

const frontend = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const root = path.dirname(frontend)
const pythonPath = path.join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
const python = existsSync(pythonPath) ? pythonPath : (process.platform === 'win32' ? 'python' : 'python3')
const children = []
let stopping = false
function stop(code = 0) {
 if (stopping) return
 stopping = true
 for (const child of children) child.kill()
 process.exitCode = code
}
function start(command, args, cwd) {
 const child = spawn(command, args, {cwd, stdio:'inherit'})
 children.push(child)
 child.on('error', error => {console.error(error.message); stop(1)})
 child.on('exit', code => {if (!stopping) stop(code ?? 1)})
}
let backendReady = false
try {
 const response = await fetch('http://127.0.0.1:8000/api/health', {signal:AbortSignal.timeout(1500)})
 backendReady = response.ok && (await response.json()).status === 'ok'
} catch {}
if (backendReady) console.log('Using existing SupplyIQ backend on port 8000.')
else start(python, ['-m','uvicorn','backend.app.main:app','--host','127.0.0.1','--port','8000'], root)
if (!backendReady) {
 const deadline = Date.now() + 30000
 while (!stopping && Date.now() < deadline) {
  try {
   const response = await fetch('http://127.0.0.1:8000/api/health', {signal:AbortSignal.timeout(1000)})
   if (response.ok && (await response.json()).status === 'ok') {backendReady = true; break}
  } catch {}
  await new Promise(resolve => setTimeout(resolve, 300))
 }
 if (!backendReady && !stopping) {console.error('SupplyIQ backend did not start. Check the Python output above.'); stop(1)}
}
if (!stopping) {
start(process.execPath, [path.join(frontend,'node_modules','vite','bin','vite.js'),'--host','127.0.0.1'], frontend)
}
process.on('SIGINT', () => stop())
process.on('SIGTERM', () => stop())
