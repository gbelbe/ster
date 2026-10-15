Feature: Keep the traces of an endpoint's graph apart from every other graph's
  As someone who queries both ontology files and SPARQL endpoints
  I want each graph to keep its own query traces, and each trace to say which graph it asked
  So that I never read the runs of one graph as the runs of another

  Background:
    Given a ttl project with a recorded run

  Scenario: An endpoint's traces are kept apart from the file's
    Given the session is on the SPARQL endpoint "https://a.example/sparql"
    When a query run is recorded
    Then the file project still lists one run
    And the endpoint's own folder lists one run

  Scenario: Two endpoints do not share traces
    Given the session is on the SPARQL endpoint "https://a.example/sparql"
    And a query run is recorded
    When the session moves to the SPARQL endpoint "https://b.example/sparql"
    Then the endpoint's own folder lists no run

  Scenario: A trace records the graph it asked
    Given the session is on the SPARQL endpoint "https://a.example/sparql"
    When a query run is recorded
    Then the run says it asked the endpoint "https://a.example/sparql"
    And the run says when the graph was fetched and loaded
