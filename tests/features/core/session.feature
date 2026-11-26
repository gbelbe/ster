Feature: Changing a session's files, in the same order whatever front-end asks

  Locking and unlocking files, and saying where a new entity is saved, are operations on the session, not on
  a screen. A refusal changes nothing, edits are written before the roles move, and the choice is
  remembered once it has been made.

  Background:
    Given a session on "gear.ttl" with "parts.ttl" beside it, read-only

  Scenario: Unlocking a file writes pending edits first, then applies, then remembers
    When "parts.ttl" is unlocked
    Then the steps ran in this order: flush, apply, remember
    And "parts.ttl" is editable

  Scenario: Locking a file again
    Given "parts.ttl" is editable
    When "parts.ttl" is locked
    Then "parts.ttl" is read-only
    And the steps ran in this order: flush, apply, remember

  Scenario: Locking the first file is refused and nothing runs
    When "gear.ttl" is locked
    Then the change is refused: "gear.ttl is always editable: entities that belong to no other file are saved in it"
    And no step ran

  Scenario: Making the taxonomy agree with the roles
    Given "parts.ttl" is editable
    When the taxonomy is made to agree with the roles
    Then the taxonomy lets "parts.ttl" be edited

  Scenario: A new entity stays in the first file when nothing else is editable
    When a new class is placed in the namespace "parts"
    Then it is saved in "gear.ttl"

  Scenario: A new entity goes to the editable file whose namespace it belongs to
    Given "parts.ttl" is editable
    When a new class is placed in the namespace "parts"
    Then it is saved in "parts.ttl"

  Scenario: No file stands out, so the choice is offered
    Given "parts.ttl" is editable
    When a new class is placed in the namespace "elsewhere"
    Then the choice is offered between "gear.ttl" and "parts.ttl"

  Scenario: The file edited last settles a tie
    Given "parts.ttl" is editable
    And "parts.ttl" was edited last
    When a new class is placed in the namespace "elsewhere"
    Then it is saved in "parts.ttl"

  Scenario: Recording a placement in another file
    When "https://example.org/parts#Nut" is recorded in "parts.ttl"
    Then the taxonomy says "parts.ttl" defines "https://example.org/parts#Nut"

  Scenario: Recording a placement in the first file leaves no record
    When "https://example.org/parts#Nut" is recorded in "gear.ttl"
    Then the taxonomy keeps no record for "https://example.org/parts#Nut"
