Feature: SHACL shapes files anywhere in the project
  A project keeps its SHACL rules in shapes files. They can sit in any folder, they are not ontology files,
  and each rule is matched against the entities of every file that was opened.

  Scenario: Shapes files are found at any depth
    Given a project folder with the ontology "zoo.ttl" and the shapes files "rules/zoo.shapes.ttl" and "a/b/more.shapes.ttl"
    When ster looks for the project's shapes files
    Then it finds "a/b/more.shapes.ttl" and "rules/zoo.shapes.ttl"

  Scenario: Hidden and tooling folders are not searched for shapes
    Given a project folder with the shapes files ".git/x.shapes.ttl" and "node_modules/y.shapes.ttl" and "ok.shapes.ttl"
    When ster looks for the project's shapes files
    Then it finds "ok.shapes.ttl"

  Scenario: A shapes file is not an ontology file
    Given a project folder with the ontology "zoo.ttl" and the shapes files "rules/zoo.shapes.ttl" and "a/b/more.shapes.ttl"
    When ster looks for the project's ontology files
    Then it finds "zoo.ttl"

  Scenario: A shape is matched against the entities of every opened file
    Given a project folder with the ontology "zoo.ttl" and the shapes files "rules/zoo.shapes.ttl" and "a/b/more.shapes.ttl"
    And the ontology defines the class "Animal" with 2 individuals
    And the shapes file "rules/zoo.shapes.ttl" has a rule on "Animal"
    When the shapes are matched against the ontology
    Then the rule on "Animal" applies to 2 entities

  Scenario: A shape aimed at a class no file defines matches nothing
    Given a project folder with the ontology "zoo.ttl" and the shapes files "rules/zoo.shapes.ttl" and "a/b/more.shapes.ttl"
    And the shapes file "rules/zoo.shapes.ttl" has a rule on "Ghost"
    When the shapes are matched against the ontology
    Then the rule on "Ghost" matches nothing

  Scenario: A new rule goes to the nearest shapes file
    Given a project folder with the ontology "zoo.ttl" and the shapes files "rules/zoo.shapes.ttl" and "a/b/more.shapes.ttl"
    When a rule is written for an entity defined in "a/zoo2.ttl"
    Then the rule goes to "a/b/more.shapes.ttl"
