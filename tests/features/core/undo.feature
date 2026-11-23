Feature: Undoing and redoing changes, in one file or several

  Every change is a step that can be taken back, whatever file it was written in. Undo and redo are
  committed changes of their own: they are saved, they bump the version, and a stale client is refused.

  Background:
    Given "gear.ttl" with the class "Wheel", and "parts.ttl" read beside it and editable with the class "Bolt"

  Scenario: Undoing a change puts the model and the file back
    When the label of "Wheel" is set to "Big wheel"
    And the last change is undone
    Then the label of "Wheel" is "Wheel" in the model and in "gear.ttl"

  Scenario: Redoing does the change again
    When the label of "Wheel" is set to "Big wheel"
    And the last change is undone
    And the last change is redone
    Then the label of "Wheel" is "Big wheel" in the model and in "gear.ttl"

  Scenario: A new change ends what could be redone
    When the label of "Wheel" is set to "Big wheel"
    And the last change is undone
    And the label of "Wheel" is set to "Round wheel"
    Then there is nothing to redo

  Scenario: Undo and redo are committed changes of their own
    When the label of "Wheel" is set to "Big wheel"
    And the last change is undone
    Then the version is 2

  Scenario: Undo takes the changes back one at a time, most recent first
    When the label of "Wheel" is set to "One"
    And the label of "Wheel" is set to "Two"
    And the last change is undone
    Then the label of "Wheel" is "One" in the model and in "gear.ttl"

  Scenario: The steps are named, most recent first
    When the label of "Wheel" is set to "One"
    And the label of "Bolt" is set to "Two"
    Then undo would undo "owl set label Bolt" then "owl set label Wheel"

  Scenario: Nothing to undo is said, not done
    When the last change is undone
    Then the answer is "nothing to undo"

  Scenario: A stale client is refused
    When the label of "Wheel" is set to "Big wheel"
    And the last change is undone based on version 0
    Then the answer is "version conflict: based on 0, current is 1"

  Scenario: A rename taken back tells the layout the other way
    When "Wheel" is renamed to "Tyre"
    And the last change is undone
    Then the layout was told "Tyre" is "Wheel" again

  Scenario: A change in another file is taken back in that file
    When the label of "Bolt" is set to "Big bolt"
    And the last change is undone
    Then the label of "Bolt" is "Bolt" in the model and in "parts.ttl"

  Scenario: A change in another file can be redone there
    When the label of "Bolt" is set to "Big bolt"
    And the last change is undone
    And the last change is redone
    Then the label of "Bolt" is "Big bolt" in the model and in "parts.ttl"

  Scenario: A change in a file that is read-only now is not undone
    When the label of "Bolt" is set to "Big bolt"
    And "parts.ttl" is locked
    And the last change is undone
    Then the answer is "parts.ttl is read-only now: unlock it to undo this change"
    And the label of "Bolt" is "Big bolt" in the model and in "parts.ttl"

  Scenario: Forgetting the history
    When the label of "Wheel" is set to "Big wheel"
    And the history is cleared
    Then there is nothing to undo
