Feature: The browser libraries a page needs ship with ster

  A first run must not depend on a network that may block the usual download sites, so the
  libraries the graph and the timeline inline are files inside ster. Only an install without
  them falls back to downloading.

  Scenario: A library that ships with ster is used without the network
    Given the network refuses every download
    When the page asks for the d3-path library
    Then the page carries the library itself
    And nothing was downloaded

  Scenario: A library missing from the install is downloaded once and kept
    Given ster has no copy of the d3-path library
    And the download site answers with the library
    When the page asks for the d3-path library
    Then the page carries the downloaded library
    And the library is kept for the next time

  Scenario: A library that can be neither found nor downloaded is left to the page
    Given ster has no copy of the d3-path library
    And the network refuses every download
    When the page asks for the d3-path library
    Then the page is given the download address instead

  Scenario: A file ster does not ship is reported as missing
    When a file ster does not ship is asked for
    Then there is no text

  Scenario: The map page carries Leaflet without the network
    Given the network refuses every download
    When the map page is opened
    Then the map page carries Leaflet itself
    And the map page names no download address for it
