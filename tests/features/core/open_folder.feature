Feature: Opening a folder opens every RDF file in it

  A project's ontology is often split over several files, so ster opens them all rather than asking for one
  "main" file. Every file is editable unless it was locked, and the person may name a metamodel file, which is
  read first and wins when two files define the same entity. The choices are kept for the project.

  Scenario: Every RDF file in the folder is open and editable
    Given a folder holding "b.ttl", "a.ttl" and "notes.md"
    When the folder is opened
    Then the open files are "a.ttl" and "b.ttl", both editable

  Scenario: The metamodel file is read first
    Given a folder holding "a.ttl", "b.ttl" and "model.ttl"
    And "model.ttl" was chosen as the metamodel
    When the folder is opened
    Then the open files are "model.ttl", "a.ttl" and "b.ttl"

  Scenario: Files locked last time open read-only
    Given a folder holding "a.ttl", "b.ttl" and "c.ttl"
    And "b.ttl" was locked
    When the folder is opened
    Then "b.ttl" is read-only and "c.ttl" is editable

  Scenario: Files in subfolders at any depth are open too
    Given a folder holding "a.ttl", "vocab/v.ttl" and "vocab/deeper/w.ttl"
    When the folder is opened
    Then the open files are "a.ttl", "w.ttl" and "v.ttl", both editable

  Scenario: Hidden and tooling folders are never looked in
    Given a folder holding "a.ttl", ".git/x.ttl" and "node_modules/y.ttl"
    When the folder is opened
    Then the open files are "a.ttl", both editable

  Scenario: A folder with no RDF file opens nothing
    Given a folder holding "notes.md"
    When the folder is opened
    Then nothing is opened

  Scenario: The choices are kept for the project
    Given a folder holding "a.ttl" and "model.ttl"
    When "model.ttl" is chosen as the metamodel and "a.ttl" is locked
    Then a later launch finds "model.ttl" as the metamodel and "a.ttl" locked

  Scenario: Choosing no metamodel is also kept, so ster does not ask again
    Given a folder holding "a.ttl"
    When no metamodel is chosen
    Then a later launch knows the question was answered and finds no metamodel
