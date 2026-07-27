"""KanunMitra MCP server — exposes the RAG core (rag.py) as tools any
MCP-compatible client (Claude Desktop, Claude Code, Cowork, etc.) can call
directly in conversation, instead of only through the Streamlit UI or the
FastAPI service.

Run directly (stdio transport, what MCP clients expect):
    python mcp_server.py

Register with Claude Desktop by adding to claude_desktop_config.json:
{
  "mcpServers": {
    "kanunmitra": {
      "command": "python",
      "args": ["C:\\path\\to\\KanunMitra\\mcp_server.py"]
    }
  }
}
"""
from mcp.server.fastmcp import FastMCP

import rag

mcp = FastMCP("kanunmitra")


@mcp.tool()
def ask_nepali_law(question: str) -> dict:
    """Answer a question about Nepali law (Labour Act 2017 and the
    Constitution of Nepal), grounded in the actual indexed text with
    citations to the exact section/article. Refuses to guess if the
    indexed law doesn't cover the question. Not legal advice — for
    informational purposes only. Works in English or Nepali.

    Args:
        question: The user's question about Nepali law.

    Returns:
        A dict with "answer" (the grounded response), "sources" (list of
        cited section/article/act/relevance-score), and "intent" (whether
        the question was routed as legal/meta/chitchat).
    """
    return rag.answer(question)


@mcp.tool()
def list_indexed_laws() -> dict:
    """List which Nepali laws/acts are currently indexed and answerable by
    ask_nepali_law, so a caller can check coverage before asking."""
    return {
        "indexed_acts": [
            "Labour Act, 2017 (2074)",
            "Constitution of Nepal",
        ],
        "note": "Only questions covered by these two indexed acts can be "
                "answered with citations. Other Nepali laws are not yet "
                "indexed.",
    }


if __name__ == "__main__":
    mcp.run()
