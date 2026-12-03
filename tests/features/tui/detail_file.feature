Feature: The detail pane says which file an entity lives in

  With several files open, rows from different files look alike. The detail of an entity from a file read
  beside the main one names that file and whether it can be edited; the main file's own entities say nothing.

  Background:
    Given "gear.ttl" with the class "Wheel", and "parts.ttl" read beside it with the class "Bolt"

  Scenario: An entity of a read-only file names it
    When the detail of "Bolt" is built
    Then the detail says "parts.ttl (read-only)"

  Scenario: An entity of an editable file names it and says so
    Given "parts.ttl" is made editable
    When the detail of "Bolt" is built
    Then the detail says "parts.ttl (editable)"

  Scenario: An entity of the main file says nothing about files
    When the detail of "Wheel" is built
    Then the detail names no file

  Scenario: The tree row of an entity of an editable file does not name the file
    Given "parts.ttl" is made editable
    When the tree row of "Bolt" is built
    Then the row says "Bolt" and names no file

  Scenario: The tree row of an entity of a read-only file keeps only the lock
    When the tree row of "Bolt" is built
    Then the row says "Bolt" and ends with the lock

  Scenario: The tree row of an entity of the main file has no mark
    When the tree row of "Wheel" is built
    Then the row says "Wheel" and names no file
