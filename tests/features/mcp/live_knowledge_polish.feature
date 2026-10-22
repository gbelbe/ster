Feature: What an agent reads about an entity, a hit and a type is short, typed and honest
  An agent that has found a name needs to read it, ask for it, and know what kind of thing it is without a second
  round of guesses. The names it reads are written the way its queries write them; a name it was given is a name it
  can hand back; a hit says what type it is; one type can be asked about on its own; and what is not read is not
  guessed. A file and an endpoint answer alike.

  Scenario: An entity sheet at an endpoint is written with short names
    Given a live session and an endpoint holding the animal "Leo"
    When an agent asks for the entity of that animal
    Then its types and its predicates are written with the prefixes
    And the address of the entity itself stays whole

  Scenario: A name the search gave asks for its entity
    Given a live session and an endpoint holding the animal "Leo"
    When an agent asks for the entity named "ster_zoo:Animal"
    Then the sheet is the one of the class Animal

  Scenario: A file's entity sheet is not rewritten
    Given the same small ontology held in a file and at an endpoint
    When an agent asks the file for the entity Animal
    Then its predicates are whole addresses and no prefix table is added

  Scenario: An instance found by label is told with its type
    Given a live session and an endpoint holding an Animal labelled "Leo the Lion"
    When an agent searches for "lion"
    Then the hit says its type is Animal

  Scenario: A search within a type asks nothing more to tell the type
    Given a live session and an endpoint holding an Animal labelled "Leo the Lion"
    When an agent searches for "lion" among the instances of Animal
    Then the hit says its type is Animal
    And no question about the types of the hits reached the endpoint

  Scenario: A search whose type question fails still gives its hits and says so
    Given a live session whose question about the types of the hits fails
    When an agent searches for "lion"
    Then the hit is given without a type
    And the answer says the types of the hits were not read, with the endpoint's message

  Scenario: The vocabulary of one type lists what links to it and what describes it
    Given a live session and an endpoint with an object property from Animal to Keeper
    When an agent asks for the vocabulary of the type Keeper
    Then the property is told as reaching Keeper

  Scenario: The vocabulary of one type tells the predicates its example uses
    Given a live session and an endpoint whose first Animal is the animal "Leo"
    When an agent asks for the vocabulary of the type Animal
    Then the example and the predicates it carries are told

  Scenario: A type nobody declared is answered with the closest declared name
    Given a live session and an endpoint with an object property from Animal to Keeper
    When an agent asks for the vocabulary of the type "Animl"
    Then the answer is an unknown type, with Animal as the closest name

  Scenario: A file answers the vocabulary of one type like an endpoint
    Given the same small ontology held in a file and at an endpoint
    When an agent asks both for the vocabulary of the type Animal
    Then both answers carry the same fields

  Scenario: The hierarchy of an endpoint is unknown until it is read, not guessed
    Given a live session whose endpoint declares rdfs:subClassOf as a property
    When an agent asks for the vocabulary of a live session
    Then no hierarchy predicate is named
