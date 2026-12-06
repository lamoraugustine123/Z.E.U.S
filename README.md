# ZEUS - Personal AI Assistant

Cross-platform desktop AI assistant inspired by J.A.R.V.I.S., starting as a text-first MVP with voice planned post-MVP.

## Architecture

- **Tauri (Rust) frontend** + **Python backend service**
- **Local LLM** via Ollama, with cloud fallback (OpenAI/Anthropic/Google)
- **Config**: YAML + environment variables (pydantic-settings)
- **Storage**: SQLite for conversations, messages, settings, plugin configs, automation logs
- **Automation**: filesystem, apps, windowsmj, clipboard, input, shell (capability-permissioned)
- **Plugins**: function-calling tool registry feeding the LLM

## Project structure

```
zeus/
├── zeus-core/          # Python backend (FastAPI + WebSocket + SQLite)
├── zeus-ui/            # Tauri + TypeScript frontend
├── zeus-cli/           # Optional headless CLI
├── docs/               # Documentation
├── Makefile            # Common dev commands
└── docker-compose.yml  # Ollama + services
```

## Quick start

### 1. Python backend

```bash
cd zeus-core
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python3 -m zeus.main   # runs on http://localhost:8765
```

### 2. Tauri UI (requires Node + Rust toolchain)

```bash
cd zeus-ui
npm install
npm run tauri dev
```

### 3. Ollama

Ensure Ollama is running (`ollama serve`) and pull a model:

```bash
ollama pull llama3.1:8b
```

## Configuration

Copy `zeus-core/config.yaml.example` to `~/.config/zeus/zeus.yaml` or set `ZEUS_*` environment variables.

## Testing

```bash
make test
```

## License

MIT
