Feature: An edit goes in the open file it belongs in

  A session can hold several files. Changing something a file defines is written in that file, without
  asking. Something new goes where its namespace says, or where entities of its kind already live. When
  that leaves several files, the one edited last wins; if it is not among them, the person chooses.

  Background:
    Given two open files "data.ttl" and "vocab.ttl"

  Scenario: Editing an entity goes in the file that defines it
    Given "ex:Brushes" is defined in "vocab.ttl"
    When "ex:Brushes" is edited
    Then the edit goes in "vocab.ttl"

  Scenario: Adding under an entity goes in the entity's file
    Given "ex:Paint" is defined in "data.ttl"
    When something is added under "ex:Paint"
    Then the edit goes in "data.ttl"

  Scenario: An entity no file defines goes in the first writable file
    When "ex:Unknown" is edited
    Then the edit goes in "data.ttl"

  Scenario: What a read-only file defines cannot be edited
    Given "ex:Brushes" is defined in "vocab.ttl"
    And "vocab.ttl" is read-only
    When "ex:Brushes" is edited
    Then the edit is refused because "vocab.ttl" is read-only

  Scenario: A new class goes in the file whose namespace its URI belongs to
    Given "vocab.ttl" owns the namespace "https://ex.org/vocab#"
    And "data.ttl" owns the namespace "https://ex.org/data#"
    When a class "https://ex.org/vocab#Brush" is created
    Then the edit goes in "vocab.ttl"

  Scenario: The longest matching namespace wins
    Given "data.ttl" owns the namespace "https://ex.org/"
    And "vocab.ttl" owns the namespace "https://ex.org/vocab#"
    When a class "https://ex.org/vocab#Brush" is created
    Then the edit goes in "vocab.ttl"

  Scenario: With no namespace match, a new property goes where properties already live
    Given "data.ttl" holds 5 properties
    And "vocab.ttl" holds 1 property
    When a property "https://other.org/#sells" is created
    Then the edit goes in "data.ttl"

  Scenario: A tie goes to the file edited last
    Given "data.ttl" holds 2 classes
    And "vocab.ttl" holds 2 classes
    And "vocab.ttl" was edited last
    When a class "https://other.org/#Thing" is created
    Then the edit goes in "vocab.ttl"

  Scenario: A tie the last-edited file is not part of is offered to the person
    Given "data.ttl" holds 2 classes
    And "vocab.ttl" holds 2 classes
    And a third open file "extra.ttl" was edited last
    When a class "https://other.org/#Thing" is created
    Then the person chooses between "data.ttl" and "vocab.ttl"

  Scenario: Nothing to go on offers every writable file
    When a class "https://other.org/#Thing" is created
    Then the person chooses between "data.ttl" and "vocab.ttl"

  Scenario: A read-only file is never a place for something new
    Given "vocab.ttl" owns the namespace "https://ex.org/vocab#"
    And "vocab.ttl" is read-only
    When a class "https://ex.org/vocab#Brush" is created
    Then the edit goes in "data.ttl"

  Scenario: With no writable file nothing can be created
    Given "data.ttl" is read-only
    And "vocab.ttl" is read-only
    When a class "https://ex.org/#Thing" is created
    Then the edit is refused with "No open file can be written."
