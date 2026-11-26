Feature: A rename never leaves a read-only file pointing at the old name

  A rename follows every reference in the files that may be edited. A read-only file is never written, so a
  statement in it that mentions the old name would keep saying it. The rename is refused instead, and the
  message says which file to unlock.

  Background:
    Given a gear file defining the class "Person"
    And a places file that says "alice" is a "Person"

  Scenario: A rename that a read-only file would be left behind by is refused
    Given the places file is read-only
    When "Person" is renamed "Human"
    Then the rename is refused with "Renaming Person would leave 1 statement in places.ttl pointing at the old name, and places.ttl is read-only. Unlock it first."
    And the gear file still defines "Person"

  Scenario: The same rename goes through when the places file is unlocked
    Given the places file is unlocked
    When "Person" is renamed "Human"
    Then the rename is accepted
    And the places file says "alice" is a "Human" once saved
