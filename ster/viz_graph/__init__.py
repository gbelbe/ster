"""The graph viz tool: draws the triples of a CONSTRUCT or DESCRIBE result as nodes and edges.

It reads, never edits: the rows come from the server's own query route, and the names of the nodes from the
session's graph. It imports no model and no store, so it can be switched off or run apart from the editor.
"""
