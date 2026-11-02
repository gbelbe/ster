Feature: The terminal browser opens on what the command line names
  As someone running ster
  I want each way of opening the browser to hand the app what I named
  So that the file, the language and the endpoint I chose are the ones shown

  Scenario: A file opens one app that loads it and then becomes the browser
    When the browser is launched on the file "zoo.ttl" in French
    Then the app is built to load "zoo.ttl" progressively in "fr"
    And the app is run
    And the launch returns the ontology the app loaded

  Scenario: A file that did not load returns no ontology
    When the browser is launched on a file the app could not load
    Then the launch returns no ontology

  Scenario: An ontology already in memory opens read-only unless a file is named
    When the browser is launched on an ontology in memory
    Then the app is built on that ontology with no file to save to
    And the app is run

  Scenario: An endpoint opens a read-only app that fetches inside its loading screen
    When the browser is launched on the endpoint "https://example.org/sparql"
    Then the app is built with the source "https://example.org/sparql" and a loader
    And the app is run
