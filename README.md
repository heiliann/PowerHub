# PowerHub


PowerHub simulates battery packs, desktop chargers and portable power stations. Follow a power reading from ingestion to a live dashboard, inject a fault, then investigate it through a read-only assistant. All devices are virtual.


## Run on Apple Silicon

Install Python 3.12 and Node.js 24+. From the repository root:

~~~sh
make setup
make direct
~~~

Open [the dashboard](http://localhost:5173) and register a local user. Direct mode uses local PostgreSQL and bypasses the broker and queues. For the complete container stack, run `make dev` followed by `make demo` after setup with Docker Compose. Run `make stop` when finished.

## Trace a device event

1. Create a virtual charger and watch its power readings. The backend rejects stale updates and ignores duplicate messages. WebSocket events tell React to fetch current state.
2. Inject a fault and acknowledge the alert. Ask “最近24小时有哪些异常？” in Local Demo. This mode uses deterministic rules and requires no external model.
3. Inspect the source records. The assistant has six read-only tools. The server limits each query to the signed-in user's devices.

Daily energy totals use trapezoidal integration. For an interval spanning midnight, PowerHub interpolates the boundary reading and allocates energy to each day separately. It skips excessive sampling gaps.

## Development

Run `make test` for Python checks, unit tests and the frontend build. The Playwright suite requires a running full stack and seeded demo account.

Built from the [FastAPI full-stack template](docs/UPSTREAM_ATTRIBUTION.md). The device simulator, telemetry pipeline, energy calculations and assistant are project-specific. [MIT license](LICENSE).
