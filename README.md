# Esp-MQTT-LLM 🚀

An end-to-end implementation of **Model Context Protocol (MCP) over MQTT** connecting a physical **ESP32 microcontroller devkit** to a remote Large Language Model (**Ollama Cloud**) via a PC-side Python agent. 

This repository allows an LLM to dynamically control hardware (such as turning on/off an onboard LED, reading the physical boot button state, and performing paced sequences like blinking) over a lightweight, message-based protocol.

---

## 🏗️ System Architecture

![System Architecture](assets/architecture.png)

```mermaid
graph TD
    User([User Prompt]) --> Agent[Ollama PC Agent]
    Agent -->|Ollama Chat API| Ollama[Ollama Cloud / gemma4:31b-cloud]
    Ollama -->|Function Calls| Agent
    Agent -->|MQTT v5.0 control/rpc| Broker[EMQX MQTT Broker]
    Broker -->|MQTT v5.0 control/rpc| ESP32[ESP32 Microcontroller]
    ESP32 -->|GPIO Control| LED((Onboard LED))
    ESP32 -->|GPIO State| Button([BOOT Button])
```

---

## 🛠️ Features & Tools

The ESP32 registers its capabilities dynamically upon connection. The agent client also exposes helper utilities to extend the LLM's physical control capabilities.

| Tool Name | Source | Description | Parameters |
| :--- | :--- | :--- | :--- |
| `led_on` | ESP32 | Turns the onboard blue LED (GPIO 2) ON | None |
| `led_off` | ESP32 | Turns the onboard blue LED (GPIO 2) OFF | None |
| `get_led_state` | ESP32 | Retrieves the current state of the LED (`on` / `off`) | None |
| `read_boot_button` | ESP32 | Reads the physical BOOT button state (GPIO 0) | None |
| `delay` | Python Agent | Pauses execution sequences (e.g. for custom blink rates) | `seconds` (number) |

---

## 📂 Repository Structure

- [main/](main/): ESP-IDF project source code, task handlers, and GPIO drivers.
- [components/esp-mcp-over-mqtt/](components/esp-mcp-over-mqtt/): Client/Server MQTT C implementation of the MCP protocol.
- [ollama_agent.py](ollama_agent.py): Python client running the interactive Ollama LLM chat loop and tool executor.
- [curious_robot/](curious_robot/): Offline LLM-driven robot simulation — environment, agent, and memory modules behind `main.py`.
- [tests/](tests/): Pytest suite for the Python side (see Testing below).
- [docs/](docs/): Mobile & web dashboard (`index.html`) plus setup guides.
- [sdkconfig.defaults](sdkconfig.defaults): Project configuration defaults (enables MQTT 5.0).

---

## ⚡ 1. Firmware Setup (ESP32)

### Prerequisites
- ESP-IDF v6.0 installed and configured on your shell.
- ESP32 devkit connected via USB.

### Build and Flash
1. Open PowerShell and activate the ESP-IDF environment:
   ```powershell
   . C:\esp\v6.0.2\esp-idf\export.ps1
   ```
2. Configure targets and clean configurations:
   ```powershell
   idf.py set-target esp32
   ```
3. Build the project:
   ```powershell
   idf.py build
   ```
4. Flash the binary and start the serial monitor (adjust COM port as needed):
   ```powershell
   idf.py -p COM16 flash monitor
   ```

> [!IMPORTANT]
> - **Wi-Fi Target**: ESP32 only supports **2.4 GHz** Wi-Fi networks. Make sure `WIFI_SSID` in `main/main.c` is configured for a 2.4 GHz AP.
> - **MQTT 5.0**: This project utilizes MQTT User Properties, requiring **MQTT v5.0** protocol support. This is enabled via `CONFIG_MQTT_PROTOCOL_5=y` in `sdkconfig.defaults`.

---

## 🧠 2. Agent Setup (PC Client)

The agent runs locally on your PC, communicating with the broker and Ollama Cloud.

### Prerequisites
1. Install client libraries:
   ```powershell
   pip install -r requirements.txt
   ```
2. Set up your environment variables:
   ```powershell
   $env:OLLAMA_API_KEY="your_ollama_key"
   $env:MQTT_BROKER_HOST="broker.emqx.io"
   ```

### Run the Agent
Execute the agent script:
```powershell
python ollama_agent.py
```

---

## 💬 Interaction Examples

Once the agent establishes connection, you can converse in plain English to control your hardware:

### Turning on the LED
```
you> turn on the led
INFO     Called led_on({}) on esp32_devkit -> {"status": "ok", "led": "on"}
agent> I've turned on the onboard LED for you.
```

### Checking the Button State
```
you> is the boot button pressed?
INFO     Called read_boot_button({}) on esp32_devkit -> {"pressed": false}
agent> No, the physical BOOT button on the board is currently released.
```

### Custom Blinking Rate (Uses local `delay` pacing)
```
you> blink the led 3 times with 1.5 sec delay
INFO     Called led_on({}) on esp32_devkit -> {"status": "ok", "led": "on"}
INFO     Local delay tool: pausing for 1.5 seconds...
INFO     Called led_off({}) on esp32_devkit -> {"status": "ok", "led": "off"}
INFO     Local delay tool: pausing for 1.5 seconds...
...
agent> I have blinked the LED 3 times with a 1.5-second delay.
```

---

## 📱 3. Mobile & Web Dashboard (Zero-Setup Control)

You can control your ESP32 directly from your phone's browser without needing any running Python script or LLM key by hosting the included HTML5 Dashboard.

### 🌐 View the Live Dashboard
The dashboard is self-contained under the `docs/` folder and is ready to be hosted forever for free on **GitHub Pages**.

### How to host it:
1. Go to your repository settings page: `https://github.com/jadhavJester/Esp-MQTT-LLM/settings/pages`
2. Under **Build and deployment**, set **Source** to `Deploy from a branch`.
3. Select the `main` branch, and change the folder option from `/ (root)` to `/docs`.
4. Click **Save**.
5. Once deployed (takes about 30 seconds), your site will be live at:
   `https://jadhavJester.github.io/Esp-MQTT-LLM/`

### Features:
- **Direct WebSockets Control**: Connects directly to `broker.emqx.io` over secure WebSockets (`wss://`).
- **Interactive Console**: Shows all incoming/outgoing JSON-RPC messages and status payloads.
- **Real-time Status Polling**: Automatically queries the ESP32's current LED and physical BOOT button state.
- **Mobile Friendly**: Designed to be responsive, touch-friendly, and lightweight for smooth control on iOS and Android.

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.

## Testing

The Python side has a pytest suite in `tests/`:

- `tests/test_ollama_agent_tools.py` — MCP-to-Ollama tool-schema conversion in `ollama_agent.py`
- `tests/test_call_device_tool.py` — tool-result text joining in `ollama_agent.call_device_tool`
- `tests/test_build_chat_tools.py` — tool merging across connected servers plus the local delay tool in `ollama_agent.py`
- `tests/test_chat_tool_call.py` — the chat loop's per-call dispatch in `ollama_agent.py`: the local delay tool, unknown-tool error, and device-tool failure path
- `tests/test_chat_loop.py` — the interactive `chat_loop` in `ollama_agent.py` (quit, EOF, plain replies, and the tool-call loop) with canned input and a stub Ollama client
- `tests/test_ollama_agent_main.py` — the `main()` entry point in `ollama_agent.py` (server-connected and 10-second-timeout paths) with a fake transport client and a fake anyio deadline scope
- `tests/test_patched_initialize_mcp_server.py` — the MCP session monkey-patch in `ollama_agent.py`, exercised with a fake transport client
- `tests/test_mcp_callbacks.py` — the MCP connect/disconnect callbacks that register server tools in `ollama_agent.py`
- `tests/test_curious_robot.py` — the offline simulation modules: `Environment` movement/proximity gating/sensing, and `MemoryManager` persistence, duplicate-rule guard, and recovery from corrupt or malformed memory files
- `tests/test_curious_robot_agent.py` — the agent's tool-dispatch routing against its advertised tool schema and error paths
- `tests/test_curious_robot_step.py` — the agent's `step()` chat loop (tool dispatch + episodic logging) with a stubbed Ollama client
- `tests/test_curious_robot_main.py` — the simulation entry point's missing-`OLLAMA_API_KEY` guard; runs only where the runtime dependencies are installed (see below), skipped otherwise
- `tests/test_curious_robot_main_loop.py` — the simulation loop in `curious_robot/main.py` (10 steps, user abort, per-step error) with mocked collaborators
- `tests/test_ollama_agent_api_key.py` — the `OLLAMA_API_KEY` → Bearer header wiring in `ollama_agent.py`, exercised by re-importing the module
- `tests/test_proxy_env.py` — the `no_proxy` normalization in `proxy_env.py` (bracketed IPv6 literals such as `[::1]`, which httpx misparses at `ollama` import time) plus a subprocess regression test proving both agent modules import with a bracketed `no_proxy` set

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

`curious_robot/` runs fully offline, except for the agent's LLM calls.
The interactive `chat_loop()` in `ollama_agent.py` needs a real `OLLAMA_API_KEY` and is not
covered end to end by the automated tests; the chat loop's per-call
dispatch is covered via `handle_tool_call` (see above), and the simulation
loop in `curious_robot/main.py` is covered with mocked collaborators (see
above). A live end-to-end run of either loop still needs a real key. Where the runtime dependencies
(`ollama`, `mcp`, `anyio`) are not installed, `tests/conftest.py`
substitutes lightweight stand-ins so the offline tests still run; with
`requirements.txt` installed, the suite runs against the real packages.
