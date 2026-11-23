Feature: The files a session holds, and what each may do

  A session has a main file, which is always editable, and files read beside it. Each of those is
  editable or read-only. Any front-end changes this the same way, and the choice is remembered for the
  next time the same files are opened.

  Background:
    Given a session on "gear.ttl" with "parts.ttl" and "places.ttl" beside it

  Scenario: Files are read-only until they are unlocked
    Then "gear.ttl" is main, "parts.ttl" is read-only and "places.ttl" is read-only

  Scenario: Unlocking a file beside the main one
    When "parts.ttl" is unlocked
    Then "gear.ttl" is main, "parts.ttl" is editable and "places.ttl" is read-only

  Scenario: Unlocking keeps the order the files were opened in
    When "places.ttl" is unlocked
    And "parts.ttl" is unlocked
    Then "parts.ttl" and "places.ttl" are editable, in that order

  Scenario: Locking a file again
    Given "parts.ttl" is unlocked
    When "parts.ttl" is locked
    Then "parts.ttl" is read-only again

  Scenario: The main file cannot be locked
    When "gear.ttl" is locked
    Then the change is refused: "gear.ttl is the main file: it is always editable"

  Scenario: A file that is not open cannot be unlocked
    When "other.ttl" is unlocked
    Then the change is refused: "other.ttl is not open in this session"

  Scenario: Making another file the main one
    Given "places.ttl" is unlocked
    When "parts.ttl" is made the main file
    Then "parts.ttl" is main, "gear.ttl" is read-only and "places.ttl" is editable

  Scenario: Making the main file the main one changes nothing
    When "gear.ttl" is made the main file
    Then "gear.ttl" is main, "parts.ttl" is read-only and "places.ttl" is read-only

  Scenario: Listing the files with their roles
    Given "parts.ttl" is unlocked
    Then the files are listed as "gear.ttl" main, "parts.ttl" editable, "places.ttl" read-only

  Scenario: What was chosen is remembered for the next time
    Given "parts.ttl" is unlocked
    When the choice is remembered and recalled
    Then "gear.ttl" is main, "parts.ttl" is editable and "places.ttl" is read-only

  Scenario: A remembered file that is gone from the disk is dropped
    Given "parts.ttl" is unlocked
    And the choice is remembered
    When "parts.ttl" is deleted and the choice is recalled
    Then "places.ttl" is the only file beside "gear.ttl", and it is read-only

  Scenario: Nothing remembered for a folder that was never a project
    When the choice is recalled without having been remembered
    Then "gear.ttl" is the only open file

  Scenario: Opening with the files that were unlocked last time
    Given "parts.ttl" is unlocked
    And the choice is remembered
    When the files are opened with "parts.ttl" and "places.ttl" beside "gear.ttl" and no unlock given
    Then beside "gear.ttl", "parts.ttl" is editable and "places.ttl" is read-only

  Scenario: An unlock that is given wins over what was remembered
    Given "parts.ttl" is unlocked
    And the choice is remembered
    When the files are opened with "parts.ttl" and "places.ttl" beside "gear.ttl" and "places.ttl" unlocked
    Then beside "gear.ttl", "parts.ttl" is read-only and "places.ttl" is editable

  Scenario: An empty unlock leaves everything read-only
    Given "parts.ttl" is unlocked
    And the choice is remembered
    When the files are opened with "parts.ttl" and "places.ttl" beside "gear.ttl" and nothing unlocked
    Then beside "gear.ttl", "parts.ttl" is read-only and "places.ttl" is read-only

  Scenario: A file that is not beside the main one cannot be unlocked
    When the files are opened with "parts.ttl" and "places.ttl" beside "gear.ttl" and "other.ttl" unlocked
    Then beside "gear.ttl", "parts.ttl" is read-only and "places.ttl" is read-only
