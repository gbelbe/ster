Feature: A live session reads its schema in parts, and says what it could not read
  The schema of an endpoint (classes, properties, the ontology header, SKOS schemes) used to be one CONSTRUCT: when
  its heaviest part timed out, the whole schema was lost and the overview reported an empty graph. Now each kind of
  term is asked on its own, the light ones first and only a few at a time, all within one budget of time; what
  answers is kept and what does not is named.

  Scenario: Each part of the schema is asked on its own
    Given an endpoint holding classes, properties and a concept scheme
    When a live session reads the schema
    Then the classes, the properties and the schemes each had a query of their own
    And the model holds all of them

  Scenario: A part that times out does not cost the others
    Given an endpoint whose object property question never answers in time
    When a live session reads the schema
    Then the classes and schemes are in the model
    And the session says the object properties could not be read, and why

  Scenario: The light questions come first and only a few are asked at a time
    Given an endpoint where every schema question takes a moment
    When a live session reads the schema
    Then no more questions were in flight than the usual number
    And the ontology header was asked before the other properties

  Scenario: A refused login still stops the session
    Given an endpoint that refuses the login on the schema question
    When a live session reads the schema
    Then the session is refused
