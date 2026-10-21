Feature: The endpoint is asked one cheap question before the reader chooses how to read it
  Opening an endpoint first checks that it can be reached and that the login is accepted, with a single ASK that
  costs the same on any size of graph. Only loading a copy then counts the triples; staying live counts nothing.

  Scenario: A reachable endpoint is confirmed before the live-or-copy question
    Given an endpoint that answers
    When the reader opens it from the menu and stays live
    Then the reader is told it is connected
    And the endpoint received one ASK query and nothing else

  Scenario: A login the endpoint refuses stops the menu before any question about reading
    Given an endpoint that refuses the login
    When the reader opens it from the menu
    Then the menu stops with the refusal
    And the reader is not asked how to read it

  Scenario: An empty default graph is reported but the menu continues
    Given an endpoint whose default graph is empty
    When the reader opens it from the menu and stays live
    Then the reader is told the default graph is empty
    And the endpoint is opened live

  Scenario: Choosing live sends no count query
    Given an endpoint that answers
    When the reader opens it from the menu and stays live
    Then no count query reached the endpoint

  Scenario: Choosing copy still sizes the endpoint before asking how much to read
    Given an endpoint that answers
    When the reader opens it from the menu and loads a copy
    Then a count query reached the endpoint after the ASK
