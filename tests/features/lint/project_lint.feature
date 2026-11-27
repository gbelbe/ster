Feature: The lint reads every opened file against every shapes file of the project
  The ontology of a project may be spread over several files, and its SHACL rules over shapes files in any folder.
  The lint reads the opened files together, so a rule applies to the entities of every file, and it says what each
  rule applies to.

  Background:
    Given a project whose ontology "zoo.ttl" defines the class Animal and the property hasOwner
    And a second file "more.ttl" with the animal Rex, who has no owner
    And a shapes file "rules/zoo.shapes.ttl" that requires every Animal to have an owner

  Scenario: A rule applies to an entity defined in another file
    When the lint reads "zoo.ttl" together with "more.ttl"
    Then the rule reports Rex as an error
    And the lint says the rule applies to 1 entity

  Scenario: A rule does not see an entity of a file that is not opened
    When the lint reads "zoo.ttl" alone
    Then the rule reports no error
    And the lint says the rule applies to 0 entities

  Scenario: A rule aimed at a class no opened file defines is a warning
    Given a shapes file "rules/ghost.shapes.ttl" aimed at the class Ghost
    When the lint reads "zoo.ttl" together with "more.ttl"
    Then the lint warns that the rule on Ghost matches nothing
    And that warning is counted with the other warnings but the line about Animal is not counted at all
