Feature: A live endpoint that stops answering is left alone
  When a live endpoint times out on two queries in a row, it is overloaded or unwell, and every further query
  only adds to its load. ster then stops asking for a short cool-down and tells the agent so, instead of letting
  it spend a full wait on each attempt. A healthy endpoint is never held back.

  Scenario: A healthy endpoint is never held back
    Given a live SPARQL endpoint that answers every query
    When an agent runs 20 queries
    Then every query was sent to the endpoint
    And none was refused as overloaded

  Scenario: One timeout does not hold anything back
    Given a live SPARQL endpoint that times out once and then answers
    When an agent runs 3 queries
    Then all 3 were sent to the endpoint

  Scenario: Two timeouts in a row make ster stop asking
    Given a live SPARQL endpoint that times out on every query
    When an agent runs 3 queries
    Then only 2 were sent to the endpoint
    And the third answer says the endpoint is overloaded and not to retry

  Scenario: The endpoint is tried again after the cool-down
    Given a live SPARQL endpoint that has just been given up on
    When the cool-down has passed and the endpoint answers
    Then the next query is answered normally
    And the queries after it are sent to the endpoint as usual

  Scenario: A probe that times out keeps the endpoint left alone
    Given a live SPARQL endpoint that has just been given up on
    When the cool-down has passed and the endpoint still times out
    Then the next query is refused again without being sent

  Scenario: The breaker can be switched off
    Given overload protection is switched off in the settings
    And a live SPARQL endpoint that times out on every query
    When an agent runs 4 queries
    Then all 4 were sent to the endpoint
