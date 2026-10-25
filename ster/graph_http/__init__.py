"""The HTTP adapter of the query side: the part that may import FastAPI.

``ster.api`` still holds the routes. What is new lives here, so that the web framework has one home that
``graph-api`` never imports: the page host that viz tools mount their pages and assets on.
"""
