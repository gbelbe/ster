Feature: Opening an endpoint live keeps no copy of its data
  An endpoint too big to load can be opened live: ster reads only its schema (classes, properties, the ontology
  header, and for SKOS the concept schemes and their top concepts) and sends every query an agent writes to the
  endpoint itself.

  Scenario: The menu offers live by default when everything would not fit
    Given an endpoint whose full content does not fit this machine
    When the reader is asked how to open it
    Then live is the default answer

  Scenario: The menu offers a copy by default when everything fits
    Given an endpoint whose full content fits this machine
    When the reader is asked how to open it
    Then a copy is the default answer

  Scenario: Live reads only the schema
    Given a live endpoint holding a schema and many individuals
    When the endpoint is opened live
    Then the session holds the classes and properties
    And the session holds no individual
    And no copy of the endpoint was saved

  Scenario: An agent's query goes to the endpoint
    Given a live endpoint holding a schema and many individuals
    And the endpoint is opened live
    When an agent runs a listing query for 25 rows
    Then the answer comes from the endpoint with 25 rows
    And the endpoint was asked for 26 rows

  Scenario: The reader is told what live means
    Given a live endpoint holding a schema and many individuals
    When the endpoint is opened live
    Then the notice says queries go to the endpoint and the tree shows the schema only

  Scenario: A schema the endpoint cannot give does not stop the session
    Given a live endpoint that cannot answer the schema question
    When the endpoint is opened live
    Then the session opens with an empty tree
    And the notice says the schema could not be read and gives the reason
    And queries still go to the endpoint

  Scenario: Refused credentials still stop the session
    Given a live endpoint that refuses the credentials
    When the endpoint is opened live and refused
    Then the opening fails with the refusal

  Scenario: A named graph cannot be opened live
    When a live source is made for a named graph
    Then it is refused with a reason
