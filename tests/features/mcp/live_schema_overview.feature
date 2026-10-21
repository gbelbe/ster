Feature: A live session reads its schema in parts, and says what it could not read
  The schema of an endpoint (classes, properties, the ontology header, SKOS schemes) used to be one CONSTRUCT: when
  its heaviest part timed out, the whole schema was lost and the overview reported an empty graph. Now each kind of
  term is asked on its own, the light ones first and only a few at a time, all within one budget of time; what
  answers is kept and what does not is named. The overview of a live session says it is live and does not state
  what it did not measure.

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

  Scenario: The overview of a live session says it is live
    Given a live session on an endpoint with a schema
    When an agent asks for the overview
    Then the overview says the mode is live
    And no request reached the endpoint

  Scenario: The overview does not claim a count it did not measure
    Given a live session on an endpoint with a schema and individuals
    When an agent asks for the overview
    Then the number of individuals and of triples are unknown, not zero
    And the classes and properties are counted from the schema

  Scenario: An overview over a schema that could not be read is not an empty graph
    Given a live session whose schema could not be read
    When an agent asks for the overview
    Then the overview says the schema is incomplete and names what is missing
    And it does not present zero counts as the content of the endpoint

  Scenario: An overview over a partly read schema says its counts are at least those
    Given a live session whose object property question timed out
    When an agent asks for the overview
    Then the overview marks its counts as incomplete
