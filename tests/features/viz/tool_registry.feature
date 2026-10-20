Feature: Viz tools are installed, then turned on
  A viz tool that is installed appears nowhere until a setting enables it, and a setting that names
  a tool which is not installed is refused with the list of what is.

  Scenario: A tool is installed and not enabled
    Given the viz tools "map" and "graph" are installed
    When only "map" is enabled
    Then the capabilities list "map"
    And the capabilities do not list "graph"

  Scenario: A setting names a tool that is not installed
    Given the viz tools "map" and "graph" are installed
    When "timeline" is enabled
    Then the registry refuses and names "timeline" and the installed tools

  Scenario: Two tools of one kind need a default
    Given two installed viz tools of the kind "map"
    When both are enabled with no default
    Then the registry refuses and asks for viz.default.map
