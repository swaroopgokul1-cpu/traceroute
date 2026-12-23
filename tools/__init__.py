"""Read-only investigation tools for the TraceRoute agent.

Agent code should normally need only this:

    from tools import call_tool, reset_evidence
"""
from tools.registry import call_tool, get_evidence, get_schemas, reset_evidence

__all__ = ["call_tool", "get_evidence", "get_schemas", "reset_evidence"]
