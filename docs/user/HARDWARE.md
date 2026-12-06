# Hardware

The Investment Analysis Engine does **not** require a GPU or an AI model. It computes every result with deterministic Python on an ordinary computer that meets the [installation](INSTALLATION.md) prerequisites.

An AI assistant, script or application can use the engine's results by reading them through the [local HTTP API](API.md). Whatever hardware that program needs is the program's own concern; the engine contains no AI model and makes no calls to one.

## Related documentation

- [Installation & Configuration](INSTALLATION.md)
- [Usage Guide](USAGE.md)
- [Local HTTP API](API.md)
