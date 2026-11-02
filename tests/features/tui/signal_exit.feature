Feature: A TUI ended by a signal leaves the terminal as it found it
  When ster is ended by a signal it does not handle, it restores that signal's
  default action before sending the signal to itself, so the process dies of it.

  Scenario: The signal is re-sent with its default action restored first
    Given ster is ended by SIGTERM with no app loop running
    When ster dies of that signal
    Then the signal's default action is restored first
    And the signal is then sent to ster's own process
