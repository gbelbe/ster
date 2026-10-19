Feature: The commit is gated by the check the git manager was given
  The manager does not know which check it runs. It asks the one it was handed to look at the file
  before committing, and stops to ask the user when what it found blocks the commit.

  Scenario: a manager given no check commits without a gate
    Given staged changes in a linked repository
    And the manager was given no check
    When the user commits
    Then the commit was made
    And the user was not asked to confirm

  Scenario Outline: a check that finds something blocking stops to ask
    Given staged changes in a linked repository
    And the manager was given a check that finds something blocking
    When the user commits and answers "<answer>" to commit anyway
    Then the commit was <made>
    And the findings were shown <times> time(s)

    Examples:
      | answer | made     | times |
      | no     | not made | 1     |
      | yes    | made     | 2     |

  Scenario: a check that finds nothing blocking lets the commit through
    Given staged changes in a linked repository
    And the manager was given a check that finds only a warning
    When the user commits
    Then the commit was made
    And the user was not asked to confirm
    And the findings were shown 1 time(s)

  Scenario Outline: the semanticlint plugin is one such check
    Given staged changes in a linked repository
    And the semanticlint plugin is <state> and the file has SKOS errors
    When the user commits and answers "no" to commit anyway
    Then the commit was <outcome>

    Examples:
      | state    | outcome  |
      | active   | not made |
      | inactive | made     |
