Feature: A new class goes in the open file it belongs in

  When several files can be edited, a new class is saved in the file whose namespace its address belongs
  to. The person is asked only when no file stands out, and nothing is asked when only the main file can
  be edited.

  Background:
    Given "gear.ttl" in the namespace "gear" and "parts.ttl" in the namespace "parts", each holding one class

  Scenario: A class in the namespace of an editable file is saved in that file
    Given "parts.ttl" may be edited too
    When a class is created in the namespace "parts"
    Then it is saved in "parts.ttl" and not in "gear.ttl"

  Scenario: A class in the namespace of the main file stays there
    Given "parts.ttl" may be edited too
    When a class is created in the namespace "gear"
    Then it is saved in "gear.ttl" and not in "parts.ttl"

  Scenario: Nothing is asked when only the main file can be edited
    When a class is created in the namespace "parts"
    Then the person was not asked where to save it
    And it is saved in "gear.ttl" and not in "parts.ttl"

  Scenario: The person chooses when no file stands out
    Given "parts.ttl" may be edited too
    When a class is created in the namespace "elsewhere" and the person chooses "parts.ttl"
    Then the person was asked where to save it
    And it is saved in "parts.ttl" and not in "gear.ttl"

  Scenario: A question the person leaves unanswered says where the class stays
    Given "parts.ttl" may be edited too
    When a class is created in the namespace "elsewhere" and the person dismisses the question
    Then the person is told "gear.ttl" keeps it
    And it is saved in "gear.ttl" and not in "parts.ttl"
