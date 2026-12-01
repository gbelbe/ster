Feature: Notes written in a file survive a save

  People annotate their Turtle files with # comments. ster rebuilds a file from its model, which has no
  place for comments, so a save must carry over the text of every statement it did not change.

  Background:
    Given a file with a note above "Shop", a note after "Brushes" and a note at the end

  Scenario: A save that changes nothing leaves the file as written
    When the file is loaded and saved
    Then the file text is unchanged

  Scenario: Changing one entity keeps the notes of the others
    When the English label of "Shop" is changed to "Store"
    And the file is saved
    Then the label of "Shop" in the file is "Store"
    And the note after "Brushes" is still in the file
    And the note at the end is still in the file

  Scenario: A changed entity keeps the note written above it
    When the English label of "Shop" is changed to "Store"
    And the file is saved
    Then the note above "Shop" is still above it

  Scenario: An entity added in ster is written after the existing ones
    When the entity "Mops" is added
    And the file is saved
    Then "Mops" is in the file
    And the note above "Shop" is still above it
