Feature: Keeping query traces tidy
  Every tool call leaves a small trace. They are grouped by day, kept for a
  limited time and size, and never allowed to clutter the project's git status.

  Scenario: A run is stored under the day it started
    When a tool call is traced on 2026-10-09
    Then its trace file is under 2026/10/09 in the trace folder

  Scenario: Old flat trace files are moved into their day
    Given trace files written before day folders existed
    When ster starts recording
    Then each file is under the day it was written

  Scenario: Days past the age limit are deleted
    Given traces from 40 days ago and from today
    When retention runs
    Then the old day is deleted and today is kept

  Scenario: The oldest days go first when the folder is too big
    Given three days of traces that together exceed the size limit
    When retention runs
    Then the oldest days are deleted until the folder is under the limit

  Scenario: Today is never deleted
    Given today's traces alone exceed the size limit
    When retention runs
    Then today's traces are kept

  Scenario: Recording survives a retention failure
    Given retention cannot delete a folder
    When a tool call is traced
    Then the trace is still written

  Scenario: The limits can be set
    Given the retention limits are set to 7 days and 10 MB in the environment
    When retention runs
    Then those limits are used

  Scenario: The trace folder stays out of git
    When ster starts recording
    Then the trace folder ignores everything in it
