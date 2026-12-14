"""The MCP adapter of the Investment Analysis Engine.

It offers the engine's versioned local HTTP API to an MCP host as tools, one tool for each API operation. It reaches the
engine only through that API, as an ordinary client with its own token, and imports nothing from the engine package.
"""
