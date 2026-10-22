Feature: A live session tells an agent which types hold data, how they connect, and what it could not find out
  On an endpoint that stays remote, an agent writing a query needs three things before it writes: which types have
  instances, how those types are linked (an object property goes from a domain to a range), and where the names it
  was given resolve to. Asking them with one condition per question, and joining the answers here, keeps every
  question one that a slow store can answer. What could not be read is named with its cause: an empty list or a
  zero is only ever a measure, never a silence. Nothing about the data itself is indexed, and nothing is read
  before an agent asks for it.

  Scenario: Serving an endpoint starts at once, whatever the size of its graph
    Given an endpoint that answers a bare question
    When the reader serves it
    Then the only question the endpoint received was the check of the connection

  Scenario: The types that hold data are told before the meta-vocabularies
    Given an endpoint whose first types are owl:Class and rdf:Property, then Animal and Keeper
    When an agent asks for the vocabulary of a live session
    Then Animal and Keeper come first, with an example subject each
    And owl:Class and rdf:Property are not given an example

  Scenario: How the types are linked comes from the object properties, not from the instances
    Given an endpoint with an object property from Animal to Keeper
    When an agent asks for the vocabulary of a live session
    Then the vocabulary says that property goes from Animal to Keeper
    And no question was asked about the predicates of any instance

  Scenario: A predicate list that could not be read says why
    Given an endpoint that never answers the question about the object properties
    When an agent asks for the vocabulary of a live session
    Then the predicates are unknown, not empty
    And the answer names the part that failed and the endpoint's own message

  Scenario: A count of a part that was not read is unknown, not zero
    Given a live session whose classes could not be read
    When an agent asks for the overview
    Then the number of classes is unknown, not zero
    And it is listed among what was not measured

  Scenario: A name is looked up in the declared names before the endpoint is asked for instances
    Given a live session on an endpoint declaring the class Animal
    When an agent searches for "anim"
    Then Animal is found with its address
    And the answer says the declared names were searched
    And no question about instances reached the endpoint

  Scenario: A name the declared names do not know is looked up among the instances of one type, within a bound
    Given a live session and an endpoint holding an Animal labelled "Leo the Lion"
    When an agent searches for "lion" among the instances of Animal
    Then the animal is found with its address
    And the question carried a limit and a short timeout

  Scenario: Finding nothing is not saying nothing exists
    Given a live session whose search among the instances fails
    When an agent searches for a name
    Then the answer says what was searched and that the search did not finish
    And it does not return an empty list as if the name were absent

  Scenario: An entity is asked for to the endpoint first
    Given a live session and an endpoint holding the animal "Leo"
    When an agent asks for the entity of that animal
    Then the sheet comes from the endpoint, with every property it holds

  Scenario: An endpoint that failed is never answered as an unknown address
    Given a live session whose endpoint answers 503 to every question about an entity
    When an agent asks for an entity nobody declared
    Then the answer is the endpoint's failure with its own message, not an unknown address

  Scenario: A query that names a term nobody knows is told before it is believed
    Given a live session whose declared names were read
    When an agent runs a query naming "Animl"
    Then the answer carries the rows the endpoint gave
    And it names "Animl" as unknown, with Animal as the closest declared name

  Scenario: A term of a part that was not read is not called unknown
    Given a live session whose classes could not be read
    When an agent runs a query naming a class
    Then the class is not reported as unknown
    And the answer says the name could not be compared

  Scenario: The check of a query's terms never waits longer than its own bound
    Given an endpoint that never answers
    When the terms of an empty answer are checked
    Then the check ends within its own short bound, not within the endpoint's long one
    And the term is reported as unchecked, not as known

  Scenario: A failure is handed to the agent with its details, as the endpoint gave them
    Given an endpoint that answers 503 with a message
    When an agent runs a query
    Then the answer carries the status and the endpoint's own message

  Scenario: The description of the query tool says what the session is
    Given a live session
    When an agent lists the tools
    Then run_sparql is described as an endpoint query with its own time limit

  Scenario: A file and an endpoint answer every knowledge tool with the same fields
    Given the same small ontology held in a file and at an endpoint
    When an agent asks both for the overview, the vocabulary, a search and an entity
    Then both answers carry the mode, whether they are complete and what was not read
