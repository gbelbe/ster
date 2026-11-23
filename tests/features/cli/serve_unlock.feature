Feature: ster serve edits the same files the editor does

  The editor lets some of the files read beside the main one be edited too. The server has no window to
  change that in, so it takes the same choice from the command line, and otherwise from what was unlocked
  beside the same file last time.

  Background:
    Given a folder holding "gear.ttl", "parts.ttl" and "places.ttl"

  Scenario: Everything beside the main file is read-only by default
    When ster serve is run on "gear.ttl" with "parts.ttl" and "places.ttl" as context
    Then the server is started with "parts.ttl" and "places.ttl" as context, and nothing unlocked

  Scenario: --unlock lets one of them be edited
    When ster serve is run on "gear.ttl" with "parts.ttl" and "places.ttl" as context, unlocking "parts.ttl"
    Then the server is started with "parts.ttl" and "places.ttl" as context, and "parts.ttl" unlocked

  Scenario: What the editor unlocked last time is unlocked again
    Given "places.ttl" was unlocked beside "gear.ttl" in the editor
    When ster serve is run on "gear.ttl" with "parts.ttl" and "places.ttl" as context
    Then the server is started with "parts.ttl" and "places.ttl" as context, and "places.ttl" unlocked

  Scenario: A file that is not context cannot be unlocked
    When ster serve is run on "gear.ttl" with "parts.ttl" as context, unlocking "places.ttl"
    Then the command is refused saying "places.ttl" is not among the context files
