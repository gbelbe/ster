Feature: A long query is given time only while the endpoint keeps answering
  A query that runs past the usual wait is either heavy and working, or stuck behind work the endpoint never
  finished. While it runs, ster asks the endpoint one trivial question at intervals: if that is answered the
  query is given time up to a ceiling, and if not the wait ends there and says the endpoint is saturated. An
  endpoint that was slow is then asked one thing at a time.

  Scenario: A heavy query on an endpoint that keeps answering is given the time it needs
    Given a live SPARQL endpoint that answers a heavy query late and every other question at once
    When an agent runs the heavy query
    Then the query is answered with its rows
    And the endpoint was asked a trivial question while the query ran

  Scenario: A query that runs past the ceiling is called too heavy, not the endpoint's fault
    Given a live SPARQL endpoint that never finishes a heavy query but answers every other question
    When an agent runs the heavy query 3 times
    Then each answer says the query is too heavy for this graph
    And no answer says the endpoint is overloaded

  Scenario: A query is given up on when the endpoint cannot answer a trivial question
    Given a live SPARQL endpoint that answers nothing in time
    When an agent runs the heavy query
    Then the answer says the endpoint is saturated and not to retry
    And it is reported as a timeout

  Scenario: After a slow answer the endpoint is asked one thing at a time
    Given a live SPARQL endpoint that answers slowly
    When an agent runs the heavy query
    And two more queries are sent at the same moment
    Then one of them is answered and the other is refused to protect the endpoint
