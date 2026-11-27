Feature: Opening a whole folder from the file chooser

  The chooser opens on a folder and offers to open every RDF file under it, all editable. The first time it
  asks for the metamodel file, which is read first; the answer and the files that were locked are kept for the
  project. Picking single files is still possible.

  Scenario: The chooser opens on the folder and lists every RDF file under it
    Given a folder holding "gear.ttl", "parts.ttl" and "vocab/labels.ttl"
    When the file chooser is opened
    Then the chooser offers to open all 3 files of the folder
    And it lists "gear.ttl", "parts.ttl" and "vocab/labels.ttl", all editable

  Scenario: Opening the whole folder opens every file, all editable
    Given a folder holding "gear.ttl" and "parts.ttl"
    And the person already said there is no metamodel file
    When the file chooser is opened and the person opens all the files
    Then the chooser hands back "gear.ttl" and "parts.ttl", both editable

  Scenario: The first time, the chooser asks for the metamodel file
    Given a folder holding "gear.ttl", "model.ttl" and "parts.ttl"
    When the file chooser is opened and the person opens all the files
    Then the chooser asks for the metamodel file
    And it offers "gear.ttl", "model.ttl", "parts.ttl" and none

  Scenario: The metamodel file is read first and the answer is kept
    Given a folder holding "gear.ttl", "model.ttl" and "parts.ttl"
    When the file chooser is opened, the person opens all the files and chooses "model.ttl" as the metamodel
    Then the chooser hands back "model.ttl", "gear.ttl" and "parts.ttl", all editable
    And "model.ttl" is remembered as the metamodel

  Scenario: Saying there is no metamodel file is kept too
    Given a folder holding "gear.ttl" and "parts.ttl"
    When the file chooser is opened, the person opens all the files and chooses no metamodel
    Then the chooser hands back "gear.ttl" and "parts.ttl", both editable
    And the question is not asked again

  Scenario: Files locked last time open read-only
    Given a folder holding "gear.ttl", "parts.ttl" and "places.ttl"
    And the person already said there is no metamodel file
    And "parts.ttl" was locked last time
    When the file chooser is opened and the person opens all the files
    Then "parts.ttl" comes back read-only and "places.ttl" editable

  Scenario: A folder with a single file offers no second question
    Given a folder holding only "gear.ttl"
    When the file chooser is opened and the person opens all the files
    Then the chooser hands back "gear.ttl", editable

  Scenario: Picking files leads to the usual file tree
    Given a folder holding "gear.ttl" and "parts.ttl"
    When the file chooser is opened and the person chooses to pick files
    Then the chooser shows the file tree

  Scenario: A folder with no RDF file goes straight to the file tree
    Given a folder with no RDF files
    When the file chooser is opened
    Then the chooser shows the file tree

  Scenario: The app opens every file of the folder
    Given a folder holding "gear.ttl", "parts.ttl" and "places.ttl"
    And the person already said there is no metamodel file
    When the app starts with nothing to open and the person opens all the files
    Then the app has "gear.ttl", "parts.ttl" and "places.ttl" open, all editable

  Scenario: A file the person locks stays locked the next time
    Given a folder holding "gear.ttl", "parts.ttl" and "places.ttl"
    And the person already said there is no metamodel file
    When the app starts with nothing to open, the person opens all the files and locks "parts.ttl"
    Then "parts.ttl" is remembered as locked for the project
