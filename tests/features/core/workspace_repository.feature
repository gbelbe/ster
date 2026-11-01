Feature: A workspace reads and writes its files through the repository it is given
  As the editor that holds several files at once
  I want the workspace to ask a repository for each file instead of reading the disk itself
  So that it runs over files or over memory alike, and the core imports no store

  Scenario: A workspace opens its files through the repository
    Given a repository holding the files "a.ttl" and "b.ttl"
    When the workspace opens "a.ttl" and "b.ttl"
    Then the workspace holds "a.ttl" and "b.ttl"

  Scenario: A file added later is loaded through the repository
    Given a repository holding the files "a.ttl" and "b.ttl"
    And a workspace opened on "a.ttl"
    When the file "b.ttl" is added to the workspace
    Then the workspace holds "a.ttl" and "b.ttl"

  Scenario: Saving a file writes it to the repository
    Given a repository holding the files "a.ttl" and "b.ttl"
    And a workspace opened on "a.ttl"
    And the top concept of "a.ttl" is renamed "Edited"
    When the workspace saves "a.ttl"
    Then the repository holds the top concept of "a.ttl" as "Edited"

  Scenario: Saving everything writes every file
    Given a repository holding the files "a.ttl" and "b.ttl"
    And a workspace opened on both files "a.ttl" and "b.ttl"
    And the top concept of every file is renamed "Edited"
    When the workspace saves everything
    Then the repository holds the top concept of "a.ttl" as "Edited"
    And the repository holds the top concept of "b.ttl" as "Edited"

  Scenario: A concept's scheme is found by climbing to its top concept
    Given a repository holding the files "a.ttl" and "b.ttl"
    And a workspace opened on "a.ttl"
    Then the scheme of the child concept is the scheme of "a.ttl"

  Scenario: A concept that is nowhere in the workspace has no scheme
    Given a repository holding the files "a.ttl" and "b.ttl"
    And a workspace opened on "a.ttl"
    Then an unknown concept has no scheme

  Scenario: Concepts that are each other's parents have no scheme
    Given a taxonomy whose two concepts are each other's parents
    Then neither of them has a scheme

  Scenario: Opening a folder loads its files into one workspace
    Given two files on disk, one mapping to a concept the other defines
    When the editor opens only the first
    Then the workspace holds the first file

  Scenario: A file that defines a missing mapping target is loaded when the reader agrees
    Given two files on disk, one mapping to a concept the other defines
    When the editor opens only the first and the reader agrees to load the rest
    Then the workspace holds both files
