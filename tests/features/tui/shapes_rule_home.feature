Feature: A new SHACL rule goes to the nearest shapes file

  Making a property mandatory writes a SHACL rule. It goes to the shapes file nearest to the file that defines
  the property. When several are equally near, the person chooses. With no shapes file, a new one is made beside
  the ontology file. Removing the rule finds it in whichever shapes file holds it.

  Scenario: The rule goes to the nearest shapes file
    Given an ontology "zoo.ttl" and the shapes files "team.shapes.ttl" and "deep/far.shapes.ttl"
    When the person makes "has owner" mandatory
    Then the rule is in "team.shapes.ttl" and in no other shapes file
    And no shapes file is created beside "zoo.ttl"

  Scenario: Equally near shapes files make the person choose
    Given an ontology "zoo.ttl" and the shapes files "a/x.shapes.ttl" and "b/y.shapes.ttl"
    When the person makes "has owner" mandatory and chooses "b/y.shapes.ttl"
    Then the person was asked to choose between "a/x.shapes.ttl" and "b/y.shapes.ttl"
    And the rule is in "b/y.shapes.ttl" and in no other shapes file

  Scenario: Without a shapes file a new one is made beside the ontology file
    Given an ontology "zoo.ttl" and the shapes files none
    When the person makes "has owner" mandatory
    Then the rule is in "zoo.shapes.ttl" and in no other shapes file

  Scenario: Removing the rule finds it in the shapes file that holds it
    Given an ontology "zoo.ttl" and the shapes files "rules/team.shapes.ttl"
    When the person makes "has owner" mandatory and then removes the rule
    Then no shapes file holds the rule

  Scenario: A rule made from the config tab goes to the nearest shapes file too
    Given an ontology "zoo.ttl" and the shapes files "team.shapes.ttl"
    When the person makes the ontology's creator mandatory from the config tab and then removes it
    Then the rule was written to "team.shapes.ttl" and later removed
