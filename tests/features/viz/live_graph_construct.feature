Feature: A graph view built from a CONSTRUCT works on a live endpoint and on a local file
  The graph view draws the triples a CONSTRUCT (or DESCRIBE) returns. On a file they are computed here; on a live
  endpoint they are asked of the endpoint, through the same guard as every other live query. The same query over
  the same data draws the same graph either way, a graph larger than the cap is cut and says so, and a failure is
  told, never drawn as an empty graph.

  Scenario: A CONSTRUCT is run at the live endpoint and drawn
    Given a live SPARQL endpoint that answers a CONSTRUCT with 3 classes and 2 subclass links
    When the graph view is asked for that CONSTRUCT
    Then the endpoint received the CONSTRUCT as written
    And the graph has 3 nodes and 2 subclass edges

  Scenario: The same CONSTRUCT draws the same graph live and local
    Given the same data on a local file and behind a live SPARQL endpoint
    When the graph view is asked for the same CONSTRUCT on both
    Then both graphs are identical

  Scenario: A graph larger than the cap is cut and says so
    Given a live SPARQL endpoint that answers with more triples than the cap
    When the graph view is asked for a CONSTRUCT
    Then the graph holds the capped number of triples
    And it says it was cut

  Scenario: An endpoint that times out gives an error, not an empty graph
    Given a live SPARQL endpoint that times out on every query
    When the graph view is asked for a CONSTRUCT
    Then the graph payload carries the endpoint's timeout and no nodes

  Scenario: A server error carries the engine note
    Given a live SPARQL endpoint that fails with HTTP 500
    When the graph view is asked for a CONSTRUCT
    Then the graph payload's error says the engine failed

  Scenario: A local file is drawn as before
    Given a local file with 3 classes and 2 subclass links
    When the graph view is asked for a CONSTRUCT
    Then the graph has 3 nodes and 2 subclass edges
    And it is not cut
