Feature: ster show and ster serve take a folder as well as a file

  A folder is opened whole: every RDF file under it, at any depth, is one graph. They are all editable except
  the ones locked last time, and the file the project chose as its metamodel is read first. There is no
  main file to name and no --context-files to list.

  Background:
    Given a folder holding "gear.ttl", "parts.ttl" and "sub/places.ttl"

  Scenario: Serving a folder serves every file in it, all editable
    When ster serve is run on the folder
    Then the server is started on "gear.ttl" with "parts.ttl" and "sub/places.ttl" beside it, all unlocked

  Scenario: A file locked last time stays read-only
    Given "parts.ttl" was locked in the project
    When ster serve is run on the folder
    Then the server is started on "gear.ttl" with "parts.ttl" and "sub/places.ttl" beside it, "sub/places.ttl" unlocked

  Scenario: The project's metamodel file is read first
    Given "parts.ttl" is the project's metamodel
    When ster serve is run on the folder
    Then the server is started on "parts.ttl" with "gear.ttl" and "sub/places.ttl" beside it, all unlocked

  Scenario: Opening a folder in the editor from the command line
    When ster show is run on the folder
    Then the editor is opened on "gear.ttl" with "parts.ttl" and "sub/places.ttl" beside it

  Scenario: A folder with no RDF file is refused
    Given an empty folder
    When ster serve is run on the folder
    Then the command is refused saying there is no RDF file under it

  Scenario: A folder already holds its context
    When ster serve is run on the folder with "parts.ttl" as context
    Then the command is refused saying a folder opens every file under it

  Scenario: The graph view of a folder shows every file in it
    When the graph view is opened on the files of the folder
    Then the graph is drawn from "gear.ttl" with "parts.ttl" and "sub/places.ttl" beside it

  Scenario: The graph view of a folder follows the project's metamodel
    Given "parts.ttl" is the project's metamodel
    When the graph view is opened on the files of the folder
    Then the graph is drawn from "parts.ttl" with "gear.ttl" and "sub/places.ttl" beside it
