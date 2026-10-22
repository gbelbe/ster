Feature: The agent page knows the show tools without a list of them
  The show_<view> tools are named after the viz tools ster has enabled, so the agent page cannot
  list them in advance. It recognises them by their name and keeps them from a model of its own,
  which would open a window the user is not looking at.

  Scenario: A show tool is recognised whatever prefix the agent gives it
    When the page reads the tool name "mcp__ster__show_road_map"
    Then it is the ster tool "show_road_map"

  Scenario: A tool of the fixed list is still recognised
    When the page reads the tool name "mcp__ster__run_sparql"
    Then it is the ster tool "run_sparql"

  Scenario: A name that is not a ster tool is left as it is
    When the page reads the tool name "web_search"
    Then it is the ster tool "web_search"

  Scenario: A model of the page is never offered a tool that opens a window
    Given ster lists the tools "run_sparql", "show_map" and "open_view"
    When the page prepares the tools of a model
    Then the model is offered "run_sparql" only
