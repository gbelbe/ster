Feature: A query trace is exported as PROV-O provenance
  An agent reviewing a past run asks for its trace as provenance. The export
  names each step and the state it reached, and a trace that cannot be trusted
  is refused rather than exported.

  Scenario: Each step keeps the state it reached
    Given a recorded run with a planned step, a started step and a completed step
    When the provenance of that run is exported
    Then the run is exported as completed
    And the planned step is exported as planned
    And the started step is exported as running
    And the completed step is exported as completed
    And the planned step keeps its objective and its natural language question

  Scenario: A completed step names the query and the result it produced
    Given a recorded run whose completed step ran query "SELECT * WHERE {}" returning 2 rows binding "entity" to "https://example.org/onto#Thing"
    When the provenance of that run is exported
    Then the completed step used that query
    And the result of the completed step has 2 rows
    And the result binds "entity" to "https://example.org/onto#Thing"

  Scenario: A trace with two events under one id is refused
    Given a recorded run in which two events share an event id
    When the provenance of that run is exported
    Then the export is refused with the error "event IDs must be unique"
